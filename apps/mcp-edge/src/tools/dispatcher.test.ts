import { describe, expect, it, vi } from 'vitest';

import { dispatchToolCall } from './dispatcher.js';
import type { ToolDefinition } from './registry.js';

vi.mock('../core/client.js', () => {
  return {
    getCoreApiClient: () => ({
      listWorkspaces: vi.fn(async () => ({
        request_id: 'req_123',
        workspace_id: null,
        workspace_revision: 0,
        data: { items: [{ id: 'ws_1', name: 'Workspace 1' }] },
        citations: [],
        warnings: [],
        next_cursor: null,
        index_revision: null,
        trace_id: null,
      })),
      knowledgeSearch: vi.fn(async () => ({
        request_id: 'req_123',
        workspace_id: 'ws_1',
        workspace_revision: 4,
        data: { items: [{ chunk_id: 'chk_1' }] },
        citations: [],
        warnings: [],
        next_cursor: null,
        index_revision: 7,
        trace_id: null,
      })),
      getNode: vi.fn(async () => ({
        request_id: 'req_123',
        workspace_id: 'ws_1',
        workspace_revision: 2,
        data: { node: { id: 'ent_1', canonical_name: 'Node' } },
        citations: [],
        warnings: [],
        next_cursor: null,
        index_revision: null,
        trace_id: null,
      })),
      getGraphNeighborhood: vi.fn(async () => ({
        request_id: 'req_123',
        workspace_id: 'ws_1',
        workspace_revision: 1,
        data: { nodes: [], edges: [], truncated: false },
        citations: [],
        warnings: [],
        next_cursor: null,
        index_revision: null,
        trace_id: null,
      })),
      readSource: vi.fn(async () => ({
        request_id: 'req_123',
        workspace_id: 'ws_1',
        workspace_revision: 1,
        data: { source_version_id: 'sv_1', text: 'hello' },
        citations: [],
        warnings: [],
        next_cursor: null,
        index_revision: null,
        trace_id: null,
      })),
      getClaimEvidence: vi.fn(async () => ({
        request_id: 'req_123',
        workspace_id: 'ws_1',
        workspace_revision: 1,
        data: { evidence: [] },
        citations: [],
        warnings: [],
        next_cursor: null,
        index_revision: null,
        trace_id: null,
      })),
      getIngestStatus: vi.fn(async () => ({
        request_id: 'req_123',
        workspace_id: 'ws_1',
        workspace_revision: 1,
        data: { source_version_id: 'sv_1', status: 'completed' },
        citations: [],
        warnings: [],
        next_cursor: null,
        index_revision: null,
        trace_id: null,
      })),
      getWorkflowStatus: vi.fn(async () => ({
        request_id: 'req_123',
        workspace_id: 'ws_1',
        workspace_revision: 1,
        data: { workflow: { run_id: 'run_1', state: 'RUNNING' } },
        citations: [],
        warnings: [],
        next_cursor: null,
        index_revision: null,
        trace_id: null,
      })),
    }),
  };
});

const principal = {
  actorId: 'issuer:subject',
  issuer: 'issuer',
  subject: 'subject',
  scopes: ['granveo:workspace:list', 'granveo:knowledge:read'],
  clientId: 'client',
};

function makeTool(name: string): ToolDefinition {
  return {
    name,
    description: name,
    inputSchema: { type: 'object', properties: {} },
    riskTier: name === 'knowledge_search' ? 'R1' : 'R0',
    isWrite: false,
    isUi: false,
  };
}

describe('dispatchToolCall', () => {
  it('dispatches workspace_list to the core API', async () => {
    const result = await dispatchToolCall(
      makeTool('workspace_list'),
      {},
      {
        principal,
        requestId: 'req_local',
      },
    );

    expect('error_code' in result).toBe(false);
    if (!('error_code' in result)) {
      expect(result.data.items).toEqual([{ id: 'ws_1', name: 'Workspace 1' }]);
    }
  });

  it('dispatches knowledge_search to the core API', async () => {
    const result = await dispatchToolCall(
      makeTool('knowledge_search'),
      { workspace_id: 'ws_1', query: 'test query' },
      {
        principal,
        requestId: 'req_local',
        workspaceId: 'ws_1',
      },
    );

    expect('error_code' in result).toBe(false);
    if (!('error_code' in result)) {
      expect(result.workspace_revision).toBe(4);
      expect(result.index_revision).toBe(7);
      expect(result.data.items).toEqual([{ chunk_id: 'chk_1' }]);
    }
  });

  it('returns validation error when required args are missing', async () => {
    const result = await dispatchToolCall(
      makeTool('node_get'),
      {},
      {
        principal,
        requestId: 'req_local',
      },
    );

    expect('error_code' in result).toBe(true);
    if ('error_code' in result) {
      expect(result.error_code).toBe('VALIDATION_ERROR');
    }
  });
});
