export * from './loader.js';
export * from './ids.js';

export const CONTRACTS_VERSION = '0.1.0' as const;

export const PROTOCOL_VERSIONS = {
  MODERN: '2026-07-28',
  LEGACY: '2025-11-25',
} as const;

export const ID_PREFIXES = {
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

export type IdPrefix = (typeof ID_PREFIXES)[keyof typeof ID_PREFIXES];
