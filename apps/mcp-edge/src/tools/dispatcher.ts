/**
 * Tool dispatcher - routes tool calls to domain API handlers.
 *
 * Per architecture section 3.1 request path:
 * 1. Host calls the public HTTPS MCP endpoint
 * 2. Dual-era MCP edge validates protocol, discovers capabilities, validates token, constructs typed command
 * 3. Domain API checks tenant membership, object ACL, tool risk policy, idempotency, revision preconditions, budget
 * 4. Read tools use hybrid retrieval; Write tools create/consume preview/approval
 *
 * Phase 1: read tools wired to Django core API via CoreApiClient.
 */

import { isWriteTool, validateToolCall } from '@granveo/policy';
import type { AuthenticatedPrincipal } from '../auth/oauth.js';
import { getCoreApiClient } from '../core/client.js';
import type { CoreApiResponse } from '../core/client.js';
import type { ToolDefinition } from './registry.js';

export interface ToolCallContext {
  principal: AuthenticatedPrincipal;
  workspaceId?: string;
  requestId: string;
  clientId?: string;
}

export interface ToolCallResult {
  request_id: string;
  workspace_id?: string;
  workspace_revision?: number;
  data: Record<string, unknown>;
  citations: unknown[];
  warnings: unknown[];
  next_cursor?: string | null;
  index_revision?: number | null;
  trace_id?: string | null;
}

export interface ToolCallError {
  error_code: string;
  message: string;
  retryable: boolean;
  safe_state: string;
  request_id: string;
  run_id?: string | null;
  required_action?: {
    type: 'reauthorize' | 'approve' | 'retry' | 'open_granveo' | 'none';
    url?: string;
    minimum_scope?: string;
  } | null;
}

function makeError(
  requestId: string,
  errorCode: string,
  message: string,
  retryable = false,
  safeState = 'No write performed',
  requiredAction: ToolCallError['required_action'] = null,
): ToolCallError {
  return {
    error_code: errorCode,
    message,
    retryable,
    safe_state: safeState,
    request_id: requestId,
    run_id: null,
    required_action: requiredAction,
  };
}

function isCoreApiError(obj: unknown): obj is ToolCallError {
  return typeof obj === 'object' && obj !== null && 'error_code' in obj;
}

function coreResponseToResult(response: CoreApiResponse, ctx: ToolCallContext): ToolCallResult {
  return {
    request_id: response.request_id ?? ctx.requestId,
    workspace_id: response.workspace_id ?? ctx.workspaceId,
    workspace_revision: response.workspace_revision ?? 0,
    data: response.data ?? {},
    citations: response.citations ?? [],
    warnings: response.warnings ?? [],
    next_cursor: response.next_cursor ?? null,
    index_revision: response.index_revision ?? null,
    trace_id: response.trace_id ?? null,
  };
}

export async function dispatchToolCall(
  tool: ToolDefinition,
  args: Record<string, unknown>,
  ctx: ToolCallContext,
): Promise<ToolCallResult | ToolCallError> {
  const validation = validateToolCall(tool.name, args, ctx.principal.scopes);
  if (!validation.allowed) {
    return makeError(
      ctx.requestId,
      'POLICY_BLOCKED',
      validation.reason ?? 'Tool call not allowed',
      false,
      'No write performed',
    );
  }

  if (isWriteTool(tool.name)) {
    if (!ctx.workspaceId) {
      return makeError(
        ctx.requestId,
        'VALIDATION_ERROR',
        'workspace_id is required for write tools',
      );
    }
  }

  const client = getCoreApiClient();
  const { principal, requestId } = ctx;

  // ── Read tools (Phase 1: wired to core API) ─────────────────────

  if (tool.name === 'workspace_list') {
    const limit = args.limit as number | undefined;
    const cursor = args.cursor as string | undefined;
    const response = await client.listWorkspaces(principal, requestId, limit, cursor);
    if (isCoreApiError(response)) return response;
    return coreResponseToResult(response, ctx);
  }

  if (tool.name === 'knowledge_search') {
    const workspaceId = args.workspace_id as string;
    if (!workspaceId) {
      return makeError(ctx.requestId, 'VALIDATION_ERROR', 'workspace_id is required');
    }
    const query = args.query as string;
    const filters = args.filters as Record<string, unknown> | undefined;
    const limit = args.limit as number | undefined;
    const cursor = args.cursor as string | undefined;
    const response = await client.knowledgeSearch(
      principal,
      requestId,
      workspaceId,
      query,
      filters,
      limit,
      cursor,
    );
    if (isCoreApiError(response)) return response;
    return coreResponseToResult(response, ctx);
  }

  if (tool.name === 'node_get') {
    const workspaceId = args.workspace_id as string;
    const nodeId = args.node_id as string;
    if (!workspaceId || !nodeId) {
      return makeError(ctx.requestId, 'VALIDATION_ERROR', 'workspace_id and node_id are required');
    }
    const response = await client.getNode(principal, requestId, workspaceId, nodeId);
    if (isCoreApiError(response)) return response;
    return coreResponseToResult(response, ctx);
  }

  if (tool.name === 'graph_neighborhood_get') {
    const workspaceId = args.workspace_id as string;
    const seedNodeIds = args.seed_node_ids as string[];
    if (!workspaceId || !seedNodeIds) {
      return makeError(
        ctx.requestId,
        'VALIDATION_ERROR',
        'workspace_id and seed_node_ids are required',
      );
    }
    const response = await client.getGraphNeighborhood(
      principal,
      requestId,
      workspaceId,
      seedNodeIds,
      args.max_depth as number | undefined,
      args.max_nodes as number | undefined,
      args.relation_types as string[] | undefined,
      args.status_filter as string[] | undefined,
    );
    if (isCoreApiError(response)) return response;
    return coreResponseToResult(response, ctx);
  }

  if (tool.name === 'source_read') {
    const workspaceId = args.workspace_id as string;
    const sourceVersionId = args.source_version_id as string;
    if (!workspaceId || !sourceVersionId) {
      return makeError(
        ctx.requestId,
        'VALIDATION_ERROR',
        'workspace_id and source_version_id are required',
      );
    }
    const response = await client.readSource(
      principal,
      requestId,
      workspaceId,
      sourceVersionId,
      args.page as number | undefined,
      args.start_offset as number | undefined,
      args.end_offset as number | undefined,
      args.max_chars as number | undefined,
    );
    if (isCoreApiError(response)) return response;
    return coreResponseToResult(response, ctx);
  }

  if (tool.name === 'claim_evidence_get') {
    const workspaceId = args.workspace_id as string;
    const claimIds = args.claim_ids as string[];
    if (!workspaceId || !claimIds) {
      return makeError(
        ctx.requestId,
        'VALIDATION_ERROR',
        'workspace_id and claim_ids are required',
      );
    }
    const response = await client.getClaimEvidence(
      principal,
      requestId,
      workspaceId,
      claimIds,
      args.stance_filter as string[] | undefined,
    );
    if (isCoreApiError(response)) return response;
    return coreResponseToResult(response, ctx);
  }

  if (tool.name === 'source_ingest_status_get') {
    const workspaceId = args.workspace_id as string;
    const sourceVersionId = args.source_version_id as string;
    if (!workspaceId || !sourceVersionId) {
      return makeError(
        ctx.requestId,
        'VALIDATION_ERROR',
        'workspace_id and source_version_id are required',
      );
    }
    const response = await client.getIngestStatus(
      principal,
      requestId,
      workspaceId,
      sourceVersionId,
    );
    if (isCoreApiError(response)) return response;
    return coreResponseToResult(response, ctx);
  }

  if (tool.name === 'workflow_status_get') {
    const workspaceId = args.workspace_id as string;
    const runId = args.run_id as string;
    if (!workspaceId || !runId) {
      return makeError(ctx.requestId, 'VALIDATION_ERROR', 'workspace_id and run_id are required');
    }
    const response = await client.getWorkflowStatus(principal, requestId, workspaceId, runId);
    if (isCoreApiError(response)) return response;
    return coreResponseToResult(response, ctx);
  }

  // ── Compute tools (Phase 2) ─────────────────────────────────────

  const computeTools = [
    'contradictions_find',
    'conversation_capture_preview',
    'graph_patch_preview',
  ];
  if (computeTools.includes(tool.name)) {
    return {
      request_id: ctx.requestId,
      workspace_id: ctx.workspaceId,
      workspace_revision: 0,
      data: { message: `${tool.name} will be implemented in Phase 2.` },
      citations: [],
      warnings: [{ code: 'UNSUPPORTED_FEATURE', message: 'Tool not yet implemented' }],
      next_cursor: null,
      index_revision: null,
      trace_id: null,
    };
  }

  // ── Write tools (Phase 2-3) ─────────────────────────────────────

  const writeTools = [
    'graph_patch_apply',
    'source_ingest_url',
    'workflow_start',
    'workflow_cancel',
    'approval_submit',
  ];
  if (writeTools.includes(tool.name)) {
    return makeError(
      ctx.requestId,
      'POLICY_BLOCKED',
      `${tool.name} is not yet implemented. Write tools arrive in Phase 2-3.`,
      false,
      'No write performed',
      { type: 'open_granveo' },
    );
  }

  // ── UI tools (Phase 2) ──────────────────────────────────────────

  if (tool.isUi) {
    return {
      request_id: ctx.requestId,
      workspace_id: ctx.workspaceId,
      workspace_revision: 0,
      data: {
        view_url: `https://app.granveo.com/w/${ctx.workspaceId}/views/${tool.name}`,
        message: `${tool.name} UI will be implemented in Phase 2.`,
      },
      citations: [],
      warnings: [{ code: 'UNSUPPORTED_FEATURE', message: 'UI tool not yet implemented' }],
      next_cursor: null,
      index_revision: null,
      trace_id: null,
    };
  }

  return makeError(ctx.requestId, 'INTERNAL_ERROR', `Unknown tool: ${tool.name}`);
}
