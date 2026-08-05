/**
 * MCP server core - handles JSON-RPC method routing.
 *
 * Per architecture section 5.2:
 * - Implement server/discover and advertise protocol versions, core capabilities, and supported extensions
 * - Validate protocol version and required per-request metadata
 * - Return deterministic tools/list ordering
 * - Support io.modelcontextprotocol/ui and io.modelcontextprotocol/tasks only when both sides advertise them
 */

import { generateRequestId } from '@granveo/contracts';
import type { AuthenticatedPrincipal } from '../auth/oauth.js';
import { dispatchToolCall } from '../tools/dispatcher.js';
import { buildToolRegistry } from '../tools/registry.js';
import { handleLegacyInitialized } from './legacy-adapter.js';
import {
  PROTOCOL_VERSION_MODERN,
  SERVER_CAPABILITIES,
  SERVER_INFO,
  isSupportedVersion,
} from './protocol.js';

export interface McpRequest {
  jsonrpc: '2.0';
  id: string | number;
  method: string;
  params?: Record<string, unknown>;
}

export interface McpResponse {
  jsonrpc: '2.0';
  id: string | number;
  result?: unknown;
  error?: {
    code: number;
    message: string;
    data?: unknown;
  };
}

const JSONRPC_ERRORS = {
  PARSE_ERROR: { code: -32700, message: 'Parse error' },
  INVALID_REQUEST: { code: -32600, message: 'Invalid request' },
  METHOD_NOT_FOUND: { code: -32601, message: 'Method not found' },
  INVALID_PARAMS: { code: -32602, message: 'Invalid params' },
  INTERNAL_ERROR: { code: -32603, message: 'Internal error' },
} as const;

function errorResponse(
  id: string | number,
  error: { code: number; message: string },
  data?: unknown,
): McpResponse {
  return { jsonrpc: '2.0', id, error: { ...error, data } };
}

function resultResponse(id: string | number, result: unknown): McpResponse {
  return { jsonrpc: '2.0', id, result };
}

export interface RequestContext {
  principal: AuthenticatedPrincipal | null;
  protocolVersion: string;
  clientCapabilities?: Record<string, unknown>;
  sessionId?: string;
  requestId: string;
}

export async function handleMcpRequest(
  request: McpRequest,
  ctx: RequestContext,
): Promise<McpResponse> {
  const { id, method, params } = request;

  if (ctx.principal === null && method !== 'initialize' && method !== 'server/discover') {
    return errorResponse(id, { code: -32001, message: 'Authentication required' });
  }

  switch (method) {
    case 'initialize':
      return handleInitialize(id, params, ctx);

    case 'notifications/initialized':
      if (ctx.sessionId) {
        handleLegacyInitialized(ctx.sessionId);
      }
      return { jsonrpc: '2.0', id: '' as const };

    case 'server/discover':
      return handleDiscover(id, ctx);

    case 'tools/list':
      return handleToolsList(id);

    case 'tools/call':
      return await handleToolsCall(id, params, ctx);

    case 'resources/list':
      return resultResponse(id, { resources: [] });

    case 'prompts/list':
      return resultResponse(id, { prompts: [] });

    case 'ping':
      return resultResponse(id, {});

    default:
      return errorResponse(id, JSONRPC_ERRORS.METHOD_NOT_FOUND);
  }
}

function handleInitialize(
  id: string | number,
  params: Record<string, unknown> | undefined,
  _ctx: RequestContext,
): McpResponse {
  const clientVersion = params?.protocolVersion as string | undefined;
  const protocolVersion =
    clientVersion && isSupportedVersion(clientVersion) ? clientVersion : PROTOCOL_VERSION_MODERN;

  const result = {
    protocolVersion,
    serverInfo: SERVER_INFO,
    capabilities: SERVER_CAPABILITIES,
  };

  return resultResponse(id, result);
}

function handleDiscover(id: string | number, _ctx: RequestContext): McpResponse {
  return resultResponse(id, {
    protocolVersions: ['2026-07-28', '2025-11-25'],
    capabilities: SERVER_CAPABILITIES,
    extensions: ['io.modelcontextprotocol/ui', 'io.modelcontextprotocol/tasks'],
    serverInfo: SERVER_INFO,
  });
}

function handleToolsList(id: string | number): McpResponse {
  const tools = buildToolRegistry();
  return resultResponse(id, {
    tools: tools.map((t) => ({
      name: t.name,
      description: t.description,
      inputSchema: t.inputSchema,
      annotations: t.annotations,
    })),
  });
}

async function handleToolsCall(
  id: string | number,
  params: Record<string, unknown> | undefined,
  ctx: RequestContext,
): Promise<McpResponse> {
  const toolName = params?.name as string | undefined;
  const args = (params?.arguments as Record<string, unknown>) ?? {};

  if (!toolName) {
    return errorResponse(id, JSONRPC_ERRORS.INVALID_PARAMS, 'Missing tool name');
  }

  if (!ctx.principal) {
    return errorResponse(id, { code: -32001, message: 'Authentication required' });
  }

  const tools = buildToolRegistry();
  const tool = tools.find((t) => t.name === toolName);

  if (!tool) {
    return errorResponse(id, JSONRPC_ERRORS.METHOD_NOT_FOUND, `Unknown tool: ${toolName}`);
  }

  const requestId = generateRequestId();
  const toolCtx = {
    principal: ctx.principal,
    workspaceId: args.workspace_id as string | undefined,
    requestId,
    clientId: ctx.principal.clientId,
  };

  const result = await dispatchToolCall(tool, args, toolCtx);

  if ('error_code' in result) {
    return resultResponse(id, {
      isError: true,
      content: [
        {
          type: 'text',
          text: JSON.stringify(result),
        },
      ],
      structuredContent: result,
    });
  }

  return resultResponse(id, {
    content: [
      {
        type: 'text',
        text: JSON.stringify(result.data),
      },
    ],
    structuredContent: result,
  });
}

export { JSONRPC_ERRORS };
