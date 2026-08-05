import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const __dirname = dirname(fileURLToPath(import.meta.url));

export interface RiskTierDef {
  name: string;
  description: string;
  examples: string[];
  required_controls: string[];
}

export interface ApprovalRequirement {
  requires_approval: boolean;
  requires_idempotency_key: boolean;
  requires_if_match_revision: boolean;
  requires_step_up_scope?: boolean;
  requires_explicit_granveo_approval?: boolean;
  requires_admin_approval?: boolean;
  blocked_by_default?: boolean;
}

export interface EgressPolicy {
  allowed_schemes: string[];
  loopback_http_allowed_in_dev: boolean;
  blocked_schemes: string[];
  blocked_cidrs: string[];
  max_redirects: number;
  max_response_size_bytes: number;
  max_response_time_seconds: number;
  dns_pinning: boolean;
}

export interface BudgetDef {
  max_wall_time_seconds: number;
  max_model_tokens: number;
  max_tool_calls: number;
  max_external_requests: number;
  max_sources: number;
  max_cost: number;
  currency: string;
}

export interface CompositionRule {
  name: string;
  description: string;
  blocked_when: Record<string, unknown>;
}

interface PolicyConfig {
  risk_tiers: Record<string, RiskTierDef>;
  tool_risk_map: Record<string, string>;
  tool_scopes: Record<string, string[]>;
  write_tools: string[];
  ui_tools: string[];
  egress_policy: EgressPolicy;
  composition_rules: CompositionRule[];
  approval_requirements: Record<string, ApprovalRequirement>;
  default_budgets: Record<string, BudgetDef>;
}

function loadPolicyConfig(): PolicyConfig {
  const configPath = join(__dirname, '..', 'config', 'policy.json');
  return JSON.parse(readFileSync(configPath, 'utf-8'));
}

const _config = loadPolicyConfig();

export const policyConfig = _config;

export function getRiskTier(toolName: string): string | undefined {
  return _config.tool_risk_map[toolName];
}

export function getToolScopes(toolName: string): string[] {
  return _config.tool_scopes[toolName] ?? [];
}

export function getApprovalRequirements(riskTier: string): ApprovalRequirement {
  return _config.approval_requirements[riskTier];
}

export function isWriteTool(toolName: string): boolean {
  return _config.write_tools.includes(toolName);
}

export function isUiTool(toolName: string): boolean {
  return _config.ui_tools.includes(toolName);
}

export function getBudget(policyProfile: string): BudgetDef {
  return _config.default_budgets[policyProfile] ?? _config.default_budgets.standard_write;
}

export function getEgressPolicy(): EgressPolicy {
  return _config.egress_policy;
}

export function getCompositionRules(): CompositionRule[] {
  return _config.composition_rules;
}

export function getAllToolNames(): string[] {
  return Object.keys(_config.tool_risk_map);
}

export function validateToolCall(
  toolName: string,
  args: Record<string, unknown>,
  grantedScopes: string[],
): { allowed: boolean; reason?: string; riskTier?: string } {
  const riskTier = getRiskTier(toolName);
  if (!riskTier) {
    return { allowed: false, reason: `Unknown tool: ${toolName}` };
  }

  const requiredScopes = getToolScopes(toolName);
  const hasScope = requiredScopes.every((scope) => grantedScopes.includes(scope));
  if (!hasScope) {
    return {
      allowed: false,
      reason: `Missing required scopes: ${requiredScopes.filter((s) => !grantedScopes.includes(s)).join(', ')}`,
      riskTier,
    };
  }

  const reqs = getApprovalRequirements(riskTier);
  if (reqs.blocked_by_default) {
    return {
      allowed: false,
      reason: `Tool ${toolName} is risk tier ${riskTier} and blocked by default`,
      riskTier,
    };
  }

  if (isWriteTool(toolName)) {
    if (reqs.requires_idempotency_key && !args.idempotency_key) {
      return {
        allowed: false,
        reason: 'Write tool requires idempotency_key',
        riskTier,
      };
    }
    if (reqs.requires_if_match_revision && args.if_match_workspace_revision === undefined) {
      return {
        allowed: false,
        reason: 'Mutating tool requires if_match_workspace_revision',
        riskTier,
      };
    }
  }

  return { allowed: true, riskTier };
}
