/**
 * Identifier generation utilities for Granveo entities.
 * Uses UUIDv7-style time-sortable identifiers with opaque prefixes.
 */

import { randomBytes } from 'node:crypto';

const ID_PREFIXES = {
  workspace: 'ws_',
  source: 'src_',
  sourceVersion: 'sv_',
  chunk: 'chk_',
  entity: 'ent_',
  claim: 'cl_',
  evidence: 'ev_',
  relation: 'rel_',
  synthesis: 'syn_',
  workflowRun: 'run_',
  stepRun: 'step_',
  approval: 'apv_',
  auditEvent: 'aud_',
  request: 'req_',
  preview: 'preview_',
} as const;

export type EntityType = keyof typeof ID_PREFIXES;

function generateTimestampHex(): string {
  const ts = Date.now();
  return ts.toString(16).padStart(12, '0');
}

export function generateId(entityType: EntityType): string {
  const prefix = ID_PREFIXES[entityType];
  const ts = generateTimestampHex();
  const rand = randomBytes(6).toString('hex');
  return `${prefix}${ts}${rand}`;
}

export function generateRequestId(): string {
  return generateId('request');
}
