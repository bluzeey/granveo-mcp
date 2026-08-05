/**
 * OAuth resource server middleware for the MCP edge.
 *
 * Per architecture section 11.1 and 11.2:
 * - Granveo acts as the OAuth resource server
 * - Support OAuth 2.1 authorization code with PKCE S256
 * - Protected Resource Metadata, Resource Indicators, issuer validation
 * - Access-token audience validation, targeted step-up scopes
 * - Never forward host token downstream (case A11)
 * - Validate signature, iss, aud/resource, exp, nbf, and scopes on every request
 */

import { createRemoteJWKSet, jwtVerify } from 'jose';

export interface TokenClaims {
  iss: string;
  sub: string;
  aud: string | string[];
  exp: number;
  nbf?: number;
  scope?: string;
  client_id?: string;
  [key: string]: unknown;
}

export interface AuthenticatedPrincipal {
  actorId: string;
  issuer: string;
  subject: string;
  scopes: string[];
  clientId?: string;
}

export class AuthError extends Error {
  constructor(
    public code: string,
    message: string,
    public statusCode = 401,
  ) {
    super(message);
  }
}

const JWKS_CACHE = new Map<string, ReturnType<typeof createRemoteJWKSet>>();

function getJWKS(jwksUrl: string) {
  let jwks = JWKS_CACHE.get(jwksUrl);
  if (!jwks) {
    jwks = createRemoteJWKSet(new URL(jwksUrl));
    JWKS_CACHE.set(jwksUrl, jwks);
  }
  return jwks;
}

export async function validateToken(
  token: string,
  config: { jwksUrl: string; issuer: string; audience?: string },
): Promise<AuthenticatedPrincipal> {
  let claims: TokenClaims;

  try {
    const { payload } = await jwtVerify(token, getJWKS(config.jwksUrl), {
      issuer: config.issuer,
      audience: config.audience,
    });
    claims = payload as TokenClaims;
  } catch (err) {
    if (err instanceof Error) {
      if (err.message.includes('expired')) {
        throw new AuthError('AUTHENTICATION_REQUIRED', 'Token expired', 401);
      }
      if (err.message.includes('aud') || err.message.includes('audience')) {
        throw new AuthError('AUTHENTICATION_REQUIRED', 'Token audience mismatch', 401);
      }
      if (err.message.includes('issuer') || err.message.includes('iss')) {
        throw new AuthError('AUTHENTICATION_REQUIRED', 'Token issuer mismatch', 401);
      }
    }
    throw new AuthError('AUTHENTICATION_REQUIRED', 'Token validation failed', 401);
  }

  const now = Math.floor(Date.now() / 1000);
  if (claims.nbf && claims.nbf > now) {
    throw new AuthError('AUTHENTICATION_REQUIRED', 'Token not yet valid', 401);
  }

  const scopes = claims.scope ? claims.scope.split(' ') : [];

  const principal: AuthenticatedPrincipal = {
    actorId: `${claims.iss}:${claims.sub}`,
    issuer: claims.iss,
    subject: claims.sub,
    scopes,
    clientId: claims.client_id,
  };

  return principal;
}

export function checkScopes(principal: AuthenticatedPrincipal, requiredScopes: string[]): string[] {
  const missing = requiredScopes.filter((s) => !principal.scopes.includes(s));
  if (missing.length > 0) {
    return missing;
  }
  return [];
}

/**
 * OAuth Protected Resource Metadata.
 * Per architecture section 5.1: GET /.well-known/oauth-protected-resource
 */
export function buildProtectedResourceMetadata(baseUrl: string, authorizationServers: string[]) {
  return {
    resource: baseUrl,
    authorization_servers: authorizationServers,
    bearer_methods_supported: ['header'],
    resource_signing_alg_values_supported: ['RS256'],
    scopes_supported: [
      'granveo:workspace:list',
      'granveo:knowledge:read',
      'granveo:graph:write',
      'granveo:sources:ingest',
      'granveo:workflows:run',
      'granveo:workflows:approve',
      'granveo:share:external',
      'granveo:admin',
    ],
  };
}
