/**
 * MCP Edge HTTP server.
 *
 * Per architecture section 5.1 endpoints:
 * - POST /mcp: Primary modern and dual-era Streamable HTTP endpoint
 * - POST /mcp/legacy: Explicit diagnostics/test endpoint for 2025-11-25
 * - GET /.well-known/oauth-protected-resource: OAuth protected resource metadata
 * - GET /healthz, GET /readyz: Liveness and dependency readiness
 *
 * Per architecture section 3.1 request path:
 * 1. Host calls the public HTTPS MCP endpoint using Streamable HTTP
 * 2. WAF, DDoS controls, TLS, origin validation, per-tool rate limits run before application routing
 * 3. Dual-era MCP edge validates protocol headers/body, discovers capabilities, validates bearer token
 * 4. Constructs a typed Granveo command
 */

import { type IncomingMessage, type ServerResponse, createServer } from 'node:http';
import {
  type AuthenticatedPrincipal,
  buildProtectedResourceMetadata,
  validateToken,
} from './auth/oauth.js';
import { handleLegacyInitialize } from './transport/legacy-adapter.js';
import {
  PROTOCOL_VERSION_MODERN,
  detectProtocolVersion,
  isLegacyVersion,
} from './transport/protocol.js';
import { type McpRequest, type RequestContext, handleMcpRequest } from './transport/server.js';

const PORT = Number.parseInt(process.env.MCP_EDGE_PORT || '3000', 10);
const KEYCLOAK_URL = process.env.KEYCLOAK_URL || 'http://localhost:8080';
const KEYCLOAK_REALM = process.env.KEYCLOAK_REALM || 'granveo';
const KEYCLOAK_JWKS_URL =
  process.env.KEYCLOAK_JWKS_URL ||
  `${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}/protocol/openid-connect/certs`;
const KEYCLOAK_ISSUER = `${KEYCLOAK_URL}/realms/${KEYCLOAK_REALM}`;
const CORE_API_URL = process.env.CORE_API_URL || 'http://localhost:8000';

async function parseBody(req: IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  for await (const chunk of req) {
    chunks.push(chunk as Buffer);
  }
  const body = Buffer.concat(chunks).toString('utf-8');
  if (!body) return null;
  try {
    return JSON.parse(body);
  } catch {
    return null;
  }
}

async function resolvePrincipal(req: IncomingMessage): Promise<AuthenticatedPrincipal | null> {
  const authHeader = req.headers.authorization;
  if (!authHeader || !authHeader.startsWith('Bearer ')) {
    return null;
  }

  const token = authHeader.slice(7);
  try {
    return await validateToken(token, {
      jwksUrl: KEYCLOAK_JWKS_URL,
      issuer: KEYCLOAK_ISSUER,
    });
  } catch (err) {
    console.error('[auth] Token validation failed:', err);
    return null;
  }
}

function sendJson(res: ServerResponse, status: number, data: unknown): void {
  const body = JSON.stringify(data);
  res.writeHead(status, {
    'Content-Type': 'application/json',
    'Content-Length': Buffer.byteLength(body),
  });
  res.end(body);
}

function sendMcpResponse(res: ServerResponse, response: unknown): void {
  sendJson(res, 200, response);
}

async function handleMcpEndpoint(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const body = await parseBody(req);
  if (!body || typeof body !== 'object') {
    sendJson(res, 400, {
      jsonrpc: '2.0',
      id: null,
      error: { code: -32700, message: 'Parse error' },
    });
    return;
  }

  const mcpRequest = body as McpRequest;
  if (mcpRequest.jsonrpc !== '2.0' || !mcpRequest.method) {
    sendJson(res, 400, {
      jsonrpc: '2.0',
      id: mcpRequest.id ?? null,
      error: { code: -32600, message: 'Invalid request' },
    });
    return;
  }

  const headerVersion = detectProtocolVersion(req.headers as Record<string, string | undefined>);
  const protocolVersion = headerVersion ?? PROTOCOL_VERSION_MODERN;
  const principal = await resolvePrincipal(req);

  const ctx: RequestContext = {
    principal,
    protocolVersion,
    clientCapabilities: undefined,
    sessionId: req.headers['mcp-session-id'] as string | undefined,
    requestId: (req.headers['mcp-request-id'] as string | undefined) || `req_${Date.now()}`,
  };

  if (isLegacyVersion(protocolVersion) && mcpRequest.method === 'initialize') {
    const legacyResult = handleLegacyInitialize({
      clientId: req.headers['mcp-client-id'] as string | undefined,
    });
    sendMcpResponse(res, {
      jsonrpc: '2.0',
      id: mcpRequest.id,
      result: legacyResult,
    });
    return;
  }

  const response = await handleMcpRequest(mcpRequest, ctx);
  sendMcpResponse(res, response);
}

async function handleOAuthMetadata(_req: IncomingMessage, res: ServerResponse): Promise<void> {
  const baseUrl = `http://localhost:${PORT}`;
  const metadata = buildProtectedResourceMetadata(baseUrl, [KEYCLOAK_ISSUER]);
  sendJson(res, 200, metadata);
}

async function handleHealthz(_req: IncomingMessage, res: ServerResponse): Promise<void> {
  sendJson(res, 200, { status: 'ok', service: 'granveo-mcp-edge', version: '0.1.0' });
}

async function handleReadyz(_req: IncomingMessage, res: ServerResponse): Promise<void> {
  try {
    const coreResponse = await fetch(`${CORE_API_URL}/readyz`, {
      signal: AbortSignal.timeout(2000),
    });
    if (!coreResponse.ok) {
      sendJson(res, 503, { status: 'not_ready', reason: 'core API not ready' });
      return;
    }
    sendJson(res, 200, { status: 'ready', dependencies: { core: 'ok' } });
  } catch {
    sendJson(res, 503, { status: 'not_ready', reason: 'core API unreachable' });
  }
}

const server = createServer(async (req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader(
    'Access-Control-Allow-Headers',
    'Content-Type, Authorization, Mcp-Protocol-Version, Mcp-Method, Mcp-Name, Mcp-Session-Id, Mcp-Client-Id, Mcp-Request-Id',
  );

  if (req.method === 'OPTIONS') {
    res.writeHead(204);
    res.end();
    return;
  }

  try {
    switch (req.url) {
      case '/mcp':
        if (req.method === 'POST') {
          await handleMcpEndpoint(req, res);
        } else {
          sendJson(res, 405, { error: 'Method not allowed' });
        }
        break;

      case '/mcp/legacy':
        if (req.method === 'POST') {
          await handleMcpEndpoint(req, res);
        } else {
          sendJson(res, 405, { error: 'Method not allowed' });
        }
        break;

      case '/.well-known/oauth-protected-resource':
        await handleOAuthMetadata(req, res);
        break;

      case '/healthz':
        await handleHealthz(req, res);
        break;

      case '/readyz':
        await handleReadyz(req, res);
        break;

      default:
        sendJson(res, 404, { error: 'Not found' });
    }
  } catch (err) {
    console.error('[server] Unhandled error:', err);
    sendJson(res, 500, { error: 'Internal error' });
  }
});

server.listen(PORT, () => {
  console.log(`Granveo MCP Edge listening on port ${PORT}`);
  console.log('  POST /mcp                          - MCP Streamable HTTP endpoint');
  console.log('  POST /mcp/legacy                   - Legacy diagnostics endpoint');
  console.log('  GET  /.well-known/oauth-protected-resource - OAuth metadata');
  console.log('  GET  /healthz                      - Liveness check');
  console.log('  GET  /readyz                       - Readiness check');
});

export { server };
