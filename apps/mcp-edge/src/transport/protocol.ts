/**
 * Protocol version constants and capability detection.
 *
 * Per architecture section 5.2 and 2.1:
 * - Target MCP 2026-07-28 (modern, stateless)
 * - Retain 2025-11-25 (legacy, initialize/session) during migration window
 * - Negotiate protocol and extensions; do not infer behavior only from host brand
 */

export const PROTOCOL_VERSION_MODERN = '2026-07-28';
export const PROTOCOL_VERSION_LEGACY = '2025-11-25';

export const SUPPORTED_VERSIONS = [PROTOCOL_VERSION_MODERN, PROTOCOL_VERSION_LEGACY] as const;

export const SERVER_CAPABILITIES = {
  tools: { listChanged: true },
  resources: { listChanged: true, subscribe: false },
  prompts: { listChanged: false },
} as const;

export const SERVER_INFO = {
  name: 'granveo-mcp',
  version: '0.1.0',
} as const;

export interface ClientCapabilities {
  protocolVersion: string;
  capabilities?: Record<string, unknown>;
  extensions?: string[];
}

export function isModernVersion(version: string): boolean {
  return version === PROTOCOL_VERSION_MODERN;
}

export function isLegacyVersion(version: string): boolean {
  return version === PROTOCOL_VERSION_LEGACY;
}

export function isSupportedVersion(version: string): boolean {
  return (SUPPORTED_VERSIONS as readonly string[]).includes(version);
}

export function detectProtocolVersion(headers: Record<string, string | undefined>): string | null {
  const headerVersion = headers['mcp-protocol-version'];
  if (headerVersion && isSupportedVersion(headerVersion)) {
    return headerVersion;
  }
  return null;
}

export function hasExtension(clientCaps: ClientCapabilities, extension: string): boolean {
  return clientCaps.extensions?.includes(extension) ?? false;
}
