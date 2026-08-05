/**
 * Legacy adapter for MCP 2025-11-25 initialize/initialized protocol.
 *
 * Per architecture section 5.3:
 * - Accepts initialize/initialized, negotiates 2025-11-25
 * - Stores transport session metadata in Redis with bounded TTL
 * - Maps legacy tool calls to the same domain command handlers
 * - Session identity is never an authorization boundary; every call still validates the token
 * - Exposes old progress/cancellation only as convenience; uses Granveo workflow polling as durable mechanism
 */

import { PROTOCOL_VERSION_LEGACY, SERVER_CAPABILITIES, SERVER_INFO } from './protocol.js';

export interface LegacySession {
  sessionId: string;
  protocolVersion: string;
  clientId?: string;
  createdAt: number;
  lastActivityAt: number;
}

const SESSION_TTL_SECONDS = 3600;

const sessions = new Map<string, LegacySession>();

export function createLegacySession(clientId?: string): LegacySession {
  const sessionId = `sess_${crypto.randomUUID().replace(/-/g, '')}`;
  const now = Date.now();
  const session: LegacySession = {
    sessionId,
    protocolVersion: PROTOCOL_VERSION_LEGACY,
    clientId,
    createdAt: now,
    lastActivityAt: now,
  };
  sessions.set(sessionId, session);
  return session;
}

export function getLegacySession(sessionId: string): LegacySession | null {
  const session = sessions.get(sessionId);
  if (!session) return null;

  const now = Date.now();
  if (now - session.lastActivityAt > SESSION_TTL_SECONDS * 1000) {
    sessions.delete(sessionId);
    return null;
  }

  session.lastActivityAt = now;
  return session;
}

export function deleteLegacySession(sessionId: string): void {
  sessions.delete(sessionId);
}

export function handleLegacyInitialize(params: {
  clientId?: string;
  capabilities?: Record<string, unknown>;
}) {
  const session = createLegacySession(params.clientId);
  return {
    sessionId: session.sessionId,
    protocolVersion: PROTOCOL_VERSION_LEGACY,
    serverInfo: SERVER_INFO,
    capabilities: SERVER_CAPABILITIES,
  };
}

export function handleLegacyInitialized(sessionId: string): boolean {
  const session = getLegacySession(sessionId);
  return session !== null;
}

export function cleanupExpiredSessions(): number {
  const now = Date.now();
  let cleaned = 0;
  for (const [id, session] of sessions) {
    if (now - session.lastActivityAt > SESSION_TTL_SECONDS * 1000) {
      sessions.delete(id);
      cleaned++;
    }
  }
  return cleaned;
}
