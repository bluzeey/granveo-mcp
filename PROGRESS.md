# Granveo MCP - Implementation Progress

## Architecture Reference

All implementation follows the **Granveo MCP Architecture Plan** PDF (Version 1.0, 28 July 2026).
Section references in code comments point to the architecture document.

---

## Phase 0: Foundations (COMPLETE)

**Goal:** Bootable polyglot monorepo with contracts, tenant models, OAuth metadata, audit model, dual-era MCP edge spike, and tool manifest CI.

**Exit criteria from the plan:**
- [x] Modern and legacy hello/search test
- [x] Scope/ACL tests
- [x] Tool manifest CI
- [x] Threat model documented (120 edge cases cataloged in tests)

### What was built

#### 1. Monorepo Scaffold
- **pnpm workspace** for TypeScript packages (apps/*, packages/*)
- **uv workspace** for Python packages (services/*, packages/*)
- **Biome** for TS lint/format, **Ruff** for Python lint/format
- **Docker Compose** (`infra/docker-compose.yml`) with:
  - `pgvector/pgvector:pg16` - PostgreSQL + pgvector for embeddings
  - `redis:7-alpine` - sessions, queue, idempotency cache
  - `minio/minio` - S3-compatible object storage (sources, artifacts, exports buckets)
  - `keycloak:26.0` - self-hosted IdP with pre-configured Granveo realm
- **Makefile** for common dev commands
- **.env.example** with all environment variables

#### 2. Contracts Package (`packages/contracts/`)
**40 JSON Schema definitions** with code generation:
- **12 canonical entity schemas** (section 7.1): Workspace, Source, SourceVersion, Chunk, EntityNode, Claim, Evidence, Relation, Synthesis, WorkflowRun, StepRun, Approval, AuditEvent
- **20 tool input schemas** (section 6.1): workspace_list through synthesis_board_open
- **3 envelope schemas**: StandardResultEnvelope (Appendix A.2), Citation (section 8.3), Warning, UniversalErrorContract (section 14.1)
- **3 workflow schemas**: Budget (section 9.2), WorkflowStatus (Appendix A.4), StateTransitions (Appendix A.5)
- **Code generation**: `pnpm run schema:generate` produces TypeScript types (`ts/`) and Python manifest (`src/granveo_contracts/_schema_manifest.py`)
- **Schema check**: `pnpm run schema:check` verifies generated types are in sync
- **ID generation**: UUIDv7-style time-sortable IDs with opaque prefixes (ws_, src_, sv_, chk_, ent_, cl_, ev_, rel_, syn_, run_, step_, apv_, aud_, req_, preview_)
- **Protocol versions**: 2026-07-28 (modern), 2025-11-25 (legacy)

#### 3. Policy Package (`packages/policy/`)
**Authoritative risk tiers and enforcement** (section 6.2, 12.2):
- **5 risk tiers** (R0-R4) with required controls
- **Tool-to-risk mapping** for all 20 tools
- **Tool-to-scope mapping** for all 20 tools (8 OAuth scopes)
- **Write tool identification** (5 tools require idempotency_key + if_match_revision)
- **UI tool identification** (4 render tools separate from data tools)
- **Egress policy**: allowed/blocked schemes, private IP CIDR blocks, redirect/size/time limits, DNS pinning
- **Composition rules**: blocks private-data read + open-world egress composition (case S03)
- **Approval requirements** per risk tier
- **Default budgets** for read_only_research, standard_write, enterprise_regulated
- **`validate_tool_call()`**: checks scopes, risk tier, idempotency, revision preconditions
- Shared JSON config consumed by both TS (MCP edge) and Python (core/workers)

#### 4. Provenance Package (`packages/provenance/`)
**Source/claim/evidence helpers** (sections 7.2, 8.3, 8.4):
- **Hashing**: SHA-256 for content, normalized-text fingerprints for similarity, quote hashing, diff hashing
- **Citation builder**: binds to source_version_id + content_hash + chunk offsets + quote_hash
- **Broken-citation detection**: verifies chunk hash matches source version (case K08)
- **Entity resolution**: layered dedup (exact hash, alias, normalized URL, text similarity), reversible merge proposals
- **Stance tracking**: supports/contradicts/qualifies/supersedes, conflict clustering, disagreement type detection

#### 5. Observability Package (`packages/observability/`)
**Trace, audit, and redaction conventions** (section 13.3):
- **OpenTelemetry setup**: W3C trace context propagation, OTLP exporter, console exporter
- **Structured logging**: structlog with JSON output, request-scoped context binding (request_id, trace_id, actor_id, tenant_id, tool, client_id)
- **Redaction**: 10 sensitive pattern matchers (bearer tokens, API keys, passwords, JWTs, private keys, credit cards, SSNs, emails), 18 sensitive dict keys
- **Audit event formatting**: who/which client/object/version/policy result/diff hash/approval/resulting revision

#### 6. Core Django Service (`services/core/`)
**Canonical models with tenant isolation** (sections 7.1, 11.3, 13.1):
- **Django 5+ + DRF** project with dev/test/production settings
- **14 models** implementing all canonical entities:
  - Workspace, WorkspaceMembership
  - Source, SourceVersion, Chunk (with pgvector VectorField)
  - EntityNode, Claim, Evidence, Relation
  - Synthesis, WorkflowRun, StepRun, Approval
  - AuditEvent, IdempotencyRecord, OutboxEvent
- **Tenant isolation**:
  - `TenantScopedManager` - enforces workspace_id filtering on every query
  - `TenantScopedModel` - base class with workspace_id, revision, timestamps
  - `for_tenant(ws_id)` method to scope queries
  - `without_tenant_filter()` for admin/diagnostics only
- **Optimistic concurrency**: `save_with_revision_check(if_match_revision)` - rejects silent overwrite, returns RevisionMismatchError with current revision
- **Workflow state machine**: `ALLOWED_TRANSITIONS` dict + `transition()` function with atomic event append + outbox (per Appendix A.5)
- **Transactional outbox**: domain commit + event record in one transaction
- **Idempotency records**: keyed by (workspace, tool, key); replays terminal result, rejects different args
- **Health/readiness endpoints**: `/healthz`, `/readyz`

#### 7. Keycloak Integration (`infra/keycloak/`)
**OAuth 2.1 + PKCE S256** (section 11.1):
- **Realm export** with:
  - `granveo` realm
  - `granveo-mcp` public client (PKCE S256, authorization code flow)
  - **8 client scopes**: granveo:workspace:list, granveo:knowledge:read, granveo:graph:write, granveo:sources:ingest, granveo:workflows:run, granveo:workflows:approve, granveo:share:external, granveo:admin
  - 2 test users (dev-user, test-admin)
  - Default scopes (workspace:list, knowledge:read) + optional step-up scopes

#### 8. MCP Edge Service (`apps/mcp-edge/`)
**Protocol handling with dual-era adapter** (sections 5.1-5.3):
- **TypeScript/Node** HTTP server with Streamable HTTP transport
- **Endpoints**:
  - `POST /mcp` - primary modern + dual-era endpoint
  - `POST /mcp/legacy` - legacy diagnostics
  - `GET /.well-known/oauth-protected-resource` - OAuth metadata
  - `GET /healthz`, `GET /readyz`
- **Dual-era adapter** (section 5.3):
  - Modern 2026-07-28: per-request protocol version, `server/discover`
  - Legacy 2025-11-25: `initialize`/`initialized` handshake, session store with TTL
  - Both map to same domain command handlers
  - Session identity never an authorization boundary
- **Tool registry**: all 20 tools with schemas from contracts package, deterministic alphabetical ordering, MCP annotations (readOnlyHint, destructiveHint, idempotentHint, openWorldHint)
- **OAuth resource server**: JWT validation against Keycloak JWKS (signature, iss, aud, exp, nbf, scopes), never passes token downstream (case A11)
- **Tool dispatcher**: validates scopes, risk tier, idempotency, revision preconditions; skeleton handlers for Phase 1

#### 9. Tests (44 tests, all passing)
**Conformance tests** (`tests/conformance/`):
- Protocol version constants
- Tool registry: 20 tools present, alphabetically sorted, each has risk tier + scopes
- Write/UI tool identification
- Schema loading: all entity, tool, envelope, and workflow schemas load
- ID generation: prefix format, uniqueness

**Security tests** (`tests/security/`):
- Tenant isolation: workspace filtering, cross-tenant ID rejection, unfiltered access
- Policy enforcement: missing scope blocks, unknown tool blocks, idempotency key required, revision precondition required
- Provenance: hash format, text normalization, quote hash determinism, citation binding, broken citation detection
- Workflow state machine: allowed/blocked transitions, terminal states, retry from failed
- Observability redaction: bearer tokens, API keys, emails, sensitive dict keys

**Host smoke tests** (`tests/host-smoke/`):
- Protocol versions
- Tool descriptions contain no secrets
- Read tools work without UI
- Fallback chain exists for every UI tool

#### 10. CI Pipeline (`.github/workflows/ci.yml`)
- **TypeScript job**: pnpm install, lint, schema generate, schema sync check, typecheck
- **Python job**: uv sync, schema generate, lint, Django check, pytest

### Architecture Decisions (ADRs)
| ID | Decision | Status |
|----|----------|--------|
| ADR-001 | One cross-host remote MCP server | Implemented |
| ADR-002 | Granveo is canonical state | Implemented (Django + PostgreSQL) |
| ADR-003 | PostgreSQL canonical graph | Implemented (pgvector, adjacency tables) |
| ADR-004 | Dual-era protocol adapter | Implemented (2026-07-28 + 2025-11-25) |
| ADR-005 | Preview/apply writes | Scaffolded (tool contracts ready) |
| ADR-006 | Backend-owned agent workflows | Scaffolded (state machine + outbox) |
| ADR-007 | No host sampling dependency | Implemented (direct model gateway planned) |
| ADR-008 | UI is progressive enhancement | Implemented (UI tools separate from data tools) |
| ADR-009 | Temporal when cross-day complexity begins | Deferred (Celery/Redis for MVP) |
| ADR-010 | No arbitrary execution tools | Implemented (structured operations only) |

---

## Phase 1: Read-only MCP (IMPLEMENTED)

**Goal:** Wire the MCP edge to the Django core API for read tools.

**Deliverables:**
- [x] `workspace_list` backed by `WorkspaceMembership` + `Workspace`
- [x] `knowledge_search` backed by ACL-first hybrid retrieval scaffolding
- [x] `node_get`, `graph_neighborhood_get`, `source_read`, `claim_evidence_get`
- [x] `source_ingest_status_get`, `workflow_status_get`
- [x] headless structured results through the MCP edge dispatcher
- [x] internal principal-header auth between MCP edge and Django core

**Exit criteria:**
- [x] Useful source-backed read path available in development
- [x] No ACL leakage in automated tests
- [ ] p95 <= 2.5s for bounded search/read not yet benchmarked against a real Postgres corpus

### What was built in Phase 1

#### 1. Core API read layer (`services/core/granveo_core/api/`)
- Added `serializers.py` for canonical wire-format output, including prefixed IDs and nested evidence spans
- Added `views.py` with 8 read endpoints:
  - `/api/workspaces`
  - `/api/knowledge/search`
  - `/api/nodes/<node_id>`
  - `/api/graph/neighborhood`
  - `/api/sources/<source_version_id>/read`
  - `/api/claims/evidence`
  - `/api/sources/<source_version_id>/ingest-status`
  - `/api/workflows/<run_id>/status`
- Added `urls.py` and mounted `/api/` in the main Django URLconf

#### 2. Retrieval and read helpers
- Added `retrieval.py` with hybrid retrieval scaffolding:
  - PostgreSQL FTS lexical search
  - OpenAI embedding hook for semantic search (`text-embedding-3-small`)
  - graph-relevance expansion
  - score fusion with the architecture-plan weights
  - duplicate suppression and degraded-mode warnings
- Added `graph.py` with:
  - bounded graph BFS for `graph_neighborhood_get`
  - node neighborhood counts for `node_get`
  - chunk text assembly for `source_read`
- Added `audit.py` for sampled R0 read audits and always-on sensitive read audits

#### 3. Django auth and model updates
- Installed `TenantContextMiddleware` into Django settings
- Replaced the stub principal resolver with:
  - Keycloak JWKS JWT validation for direct API access
  - trusted internal `X-Granveo-*` principal headers for MCP edge to core calls
- Added `Chunk.text` to support the `source_read` path without MinIO round-trips
- Generated initial Django migrations and added an additional migration for:
  - GIN FTS index on `chunks.text`
  - HNSW pgvector index on `chunks.embedding`

#### 4. MCP edge read-tool wiring (`apps/mcp-edge/src/`)
- Added `core/client.ts` for internal HTTP calls to Django core
- Switched `tools/dispatcher.ts` from Phase 0 skeleton responses to real core-API calls for all 8 read tools
- Preserved the exact result envelope shape expected by the MCP contracts

#### 5. Tests added in Phase 1
- Added `tests/conformance/test_read_api.py` covering:
  - `workspace_list`
  - `node_get`
  - `graph_neighborhood_get`
  - `source_read`
  - `claim_evidence_get`
  - `source_ingest_status_get`
  - `workflow_status_get`
  - `knowledge_search` envelope behavior
- Added `apps/mcp-edge/src/tools/dispatcher.test.ts` to verify the MCP edge dispatches read tools to the core API client

#### 6. Verification
- Python tests: `52 passed`
- MCP edge Vitest: `3 passed`
- TypeScript typecheck: passing
- Django `manage.py check`: passing

---

## How to Run

### Initial setup
```bash
make install          # pnpm + uv
make dev-up           # start Postgres, Redis, MinIO, Keycloak
```

### Schema generation
```bash
make schema           # generate TS + Python types from JSON Schema
make schema-check     # verify generated types are in sync
```

### Lint and test
```bash
make lint             # TS + Python lint
make typecheck        # TS + Python type checking
make test             # TS + Python tests
```

### Django
```bash
cd services/core
uv run python manage.py makemigrations
uv run python manage.py migrate
uv run python manage.py runserver
```

### MCP Edge
```bash
cd apps/mcp-edge
pnpm run dev          # starts on port 3000
```

### Environment
Copy `.env.example` to `.env` and adjust as needed.
