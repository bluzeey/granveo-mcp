/**
 * Core API client - HTTP client for the Django domain API.
 *
 * Per architecture section 3.1 request path:
 * 2. The dual-era MCP edge validates protocol headers/body, discovers capabilities,
 *    validates the bearer token, and constructs a typed Granveo command.
 * 3. The domain API checks tenant membership, object ACL, tool risk policy.
 *
 * Per case A11: never forward the host bearer token downstream.
 * The edge forwards resolved principal context via internal X-Granveo-* headers.
 */

import type { AuthenticatedPrincipal } from '../auth/oauth.js';

export interface CoreApiConfig {
  baseUrl: string;
  timeout: number;
}

export interface CoreApiResponse {
  request_id: string;
  workspace_id: string | null;
  workspace_revision: number;
  data: Record<string, unknown>;
  citations: unknown[];
  warnings: unknown[];
  next_cursor: string | null;
  index_revision: number | null;
  trace_id: string | null;
}

export interface CoreApiError {
  error_code: string;
  message: string;
  retryable: boolean;
  safe_state: string;
  request_id: string;
  run_id: string | null;
  required_action: {
    type: 'reauthorize' | 'approve' | 'retry' | 'open_granveo' | 'none';
    url?: string;
    minimum_scope?: string;
  } | null;
}

export function buildInternalHeaders(
  principal: AuthenticatedPrincipal,
  requestId: string,
  workspaceId?: string,
): Record<string, string> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    'X-Granveo-Actor-Id': principal.actorId,
    'X-Granveo-Issuer': principal.issuer,
    'X-Granveo-Scopes': principal.scopes.join(','),
    'X-Request-Id': requestId,
  };
  if (principal.clientId) {
    headers['X-Granveo-Client-Id'] = principal.clientId;
  }
  if (workspaceId) {
    headers['X-Granveo-Workspace'] = workspaceId;
  }
  return headers;
}

export class CoreApiClient {
  private baseUrl: string;
  private timeout: number;

  constructor(config: CoreApiConfig) {
    this.baseUrl = config.baseUrl;
    this.timeout = config.timeout;
  }

  private async request(
    method: 'GET' | 'POST',
    path: string,
    principal: AuthenticatedPrincipal,
    requestId: string,
    workspaceId?: string,
    body?: Record<string, unknown>,
    queryParams?: Record<string, string>,
  ): Promise<CoreApiResponse | CoreApiError> {
    let url = `${this.baseUrl}${path}`;
    if (queryParams && Object.keys(queryParams).length > 0) {
      const params = new URLSearchParams(queryParams);
      url += `?${params.toString()}`;
    }

    const headers = buildInternalHeaders(principal, requestId, workspaceId);

    try {
      const controller = new AbortController();
      const timeoutId = setTimeout(() => controller.abort(), this.timeout);

      const response = await fetch(url, {
        method,
        headers,
        body: body ? JSON.stringify(body) : undefined,
        signal: controller.signal,
      });

      clearTimeout(timeoutId);

      const json = (await response.json()) as Record<string, unknown>;

      if (!response.ok) {
        return json as unknown as CoreApiError;
      }

      return json as unknown as CoreApiResponse;
    } catch (err) {
      return {
        error_code: 'RETRYABLE_UPSTREAM',
        message: err instanceof Error ? err.message : 'Core API request failed',
        retryable: true,
        safe_state: 'No write performed',
        request_id: requestId,
        run_id: null,
        required_action: { type: 'retry' },
      };
    }
  }

  async listWorkspaces(
    principal: AuthenticatedPrincipal,
    requestId: string,
    limit?: number,
    cursor?: string,
  ): Promise<CoreApiResponse | CoreApiError> {
    const params: Record<string, string> = {};
    if (limit) params.limit = String(limit);
    if (cursor) params.cursor = cursor;
    return this.request(
      'GET',
      '/api/workspaces',
      principal,
      requestId,
      undefined,
      undefined,
      params,
    );
  }

  async knowledgeSearch(
    principal: AuthenticatedPrincipal,
    requestId: string,
    workspaceId: string,
    query: string,
    filters?: Record<string, unknown>,
    limit?: number,
    cursor?: string,
  ): Promise<CoreApiResponse | CoreApiError> {
    return this.request('POST', '/api/knowledge/search', principal, requestId, workspaceId, {
      workspace_id: workspaceId,
      query,
      filters: filters ?? {},
      limit: limit ?? 12,
      cursor: cursor ?? null,
    });
  }

  async getNode(
    principal: AuthenticatedPrincipal,
    requestId: string,
    workspaceId: string,
    nodeId: string,
  ): Promise<CoreApiResponse | CoreApiError> {
    return this.request(
      'GET',
      `/api/nodes/${nodeId}`,
      principal,
      requestId,
      workspaceId,
      undefined,
      { workspace_id: workspaceId },
    );
  }

  async getGraphNeighborhood(
    principal: AuthenticatedPrincipal,
    requestId: string,
    workspaceId: string,
    seedNodeIds: string[],
    maxDepth?: number,
    maxNodes?: number,
    relationTypes?: string[],
    statusFilter?: string[],
  ): Promise<CoreApiResponse | CoreApiError> {
    return this.request('POST', '/api/graph/neighborhood', principal, requestId, workspaceId, {
      workspace_id: workspaceId,
      seed_node_ids: seedNodeIds,
      max_depth: maxDepth ?? 1,
      max_nodes: maxNodes ?? 50,
      relation_types: relationTypes,
      status_filter: statusFilter,
    });
  }

  async readSource(
    principal: AuthenticatedPrincipal,
    requestId: string,
    workspaceId: string,
    sourceVersionId: string,
    page?: number,
    startOffset?: number,
    endOffset?: number,
    maxChars?: number,
  ): Promise<CoreApiResponse | CoreApiError> {
    const params: Record<string, string> = { workspace_id: workspaceId };
    if (page) params.page = String(page);
    if (startOffset !== undefined) params.start_offset = String(startOffset);
    if (endOffset !== undefined) params.end_offset = String(endOffset);
    if (maxChars) params.max_chars = String(maxChars);
    return this.request(
      'GET',
      `/api/sources/${sourceVersionId}/read`,
      principal,
      requestId,
      workspaceId,
      undefined,
      params,
    );
  }

  async getClaimEvidence(
    principal: AuthenticatedPrincipal,
    requestId: string,
    workspaceId: string,
    claimIds: string[],
    stanceFilter?: string[],
  ): Promise<CoreApiResponse | CoreApiError> {
    return this.request('POST', '/api/claims/evidence', principal, requestId, workspaceId, {
      workspace_id: workspaceId,
      claim_ids: claimIds,
      stance_filter: stanceFilter,
    });
  }

  async getIngestStatus(
    principal: AuthenticatedPrincipal,
    requestId: string,
    workspaceId: string,
    sourceVersionId: string,
  ): Promise<CoreApiResponse | CoreApiError> {
    return this.request(
      'GET',
      `/api/sources/${sourceVersionId}/ingest-status`,
      principal,
      requestId,
      workspaceId,
      undefined,
      { workspace_id: workspaceId },
    );
  }

  async getWorkflowStatus(
    principal: AuthenticatedPrincipal,
    requestId: string,
    workspaceId: string,
    runId: string,
  ): Promise<CoreApiResponse | CoreApiError> {
    return this.request(
      'GET',
      `/api/workflows/${runId}/status`,
      principal,
      requestId,
      workspaceId,
      undefined,
      { workspace_id: workspaceId },
    );
  }
}

let _client: CoreApiClient | null = null;

export function getCoreApiClient(): CoreApiClient {
  if (_client === null) {
    const baseUrl = process.env.CORE_API_URL || 'http://localhost:8000';
    const timeout = Number.parseInt(process.env.CORE_API_TIMEOUT || '5000', 10);
    _client = new CoreApiClient({ baseUrl, timeout });
  }
  return _client;
}
