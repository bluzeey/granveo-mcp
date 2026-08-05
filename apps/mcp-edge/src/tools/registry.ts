/**
 * MCP Tool registry - all 20 tools from the architecture plan.
 *
 * Per architecture section 6.1:
 * - One recognizable user goal per tool
 * - All domain IDs are opaque stable IDs; workspace_id is explicit and re-authorized on every call
 * - All writes require idempotency_key; mutating existing objects also require if_match_revision
 * - Outputs include request_id, workspace_revision, warnings, citations/resource links, and typed error details
 * - MCP annotations are accurate but treated as hints; Granveo risk tiers and policy are authoritative
 * - Tool descriptions never contain secrets, tenant-specific data, hidden instructions, or changing policy
 * - Data tools and render tools are separate to prevent unnecessary iframe remounts
 */

import { loadAllSchemas } from '@granveo/contracts';
import { isUiTool, isWriteTool, policyConfig } from '@granveo/policy';

export interface ToolDefinition {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
  riskTier: string;
  isWrite: boolean;
  isUi: boolean;
  annotations?: {
    readOnlyHint?: boolean;
    destructiveHint?: boolean;
    idempotentHint?: boolean;
    openWorldHint?: boolean;
  };
}

function buildToolAnnotations(toolName: string, riskTier: string) {
  const isUi = isUiTool(toolName);

  if (isUi) {
    return { readOnlyHint: true };
  }

  switch (riskTier) {
    case 'R0':
      return { readOnlyHint: true };
    case 'R1':
      return { readOnlyHint: true, openWorldHint: toolName === 'knowledge_search' };
    case 'R2':
      return { destructiveHint: false, idempotentHint: true };
    case 'R3':
      return { destructiveHint: true, idempotentHint: true };
    case 'R4':
      return { destructiveHint: true, idempotentHint: true };
    default:
      return {};
  }
}

const TOOL_DESCRIPTIONS: Record<string, string> = {
  workspace_list: 'List Granveo workspaces the current user can access.',
  knowledge_search:
    'Search the Granveo knowledge base with hybrid lexical, semantic, and graph retrieval. Returns evidence-backed results with citations.',
  node_get:
    'Fetch a single entity node with its version, permissions, and concise neighborhood counts.',
  graph_neighborhood_get: 'Get a bounded, paginated subgraph around seed entity nodes.',
  source_read:
    'Read a specific source version with page/offset range, extraction warnings, and citations.',
  claim_evidence_get:
    'Get supporting, contradicting, and qualifying evidence for specified claims.',
  contradictions_find:
    'Analyze a bounded set of claims and return conflict clusters showing where sources disagree.',
  conversation_capture_preview:
    'Convert selected conversation messages into a proposed graph patch (non-persistent preview).',
  graph_patch_preview:
    'Validate and deduplicate a proposed graph patch, returning an exact diff and risk assessment.',
  graph_patch_apply:
    'Apply an approved graph patch atomically using the exact diff hash and revision precondition.',
  source_ingest_url:
    'Create a source ingestion job from a URL after SSRF and rights policy checks.',
  source_ingest_status_get: 'Check the extraction and indexing progress of a source ingestion job.',
  workflow_start:
    'Start an allowlisted Granveo workflow with explicit budget and policy constraints.',
  workflow_status_get:
    'Get the current state, progress, pending approvals, budget, and partial artifacts of a workflow run.',
  workflow_cancel:
    'Request cooperative cancellation of a running workflow with compensation where possible.',
  approval_submit: 'Approve or reject a pending diff hash or provide validated workflow input.',
  graph_view_open: 'Open a bounded interactive graph view for inspecting entity relationships.',
  source_reader_open:
    'Open a source reader view showing the source content with evidence highlights and related claims.',
  workflow_view_open:
    'Open a workflow run view showing timeline, budgets, approvals, logs, and outputs.',
  synthesis_board_open:
    'Open a synthesis board view showing sections, claims, citations, and unresolved conflicts.',
};

export function buildToolRegistry(): ToolDefinition[] {
  const schemas = loadAllSchemas();
  const toolSchemaList = Array.from(schemas.values()).filter((s) =>
    s.$id?.includes('/schemas/tools/'),
  );

  const tools: ToolDefinition[] = [];

  for (const [toolName, riskTier] of Object.entries(policyConfig.tool_risk_map)) {
    const schemaKey = `https://granveo.com/schemas/tools/${toolName.replace(/_/g, '-')}.json`;
    const schema = toolSchemaList.find((s) => s.$id === schemaKey);

    const inputSchema = schema
      ? {
          type: (schema.type as string) ?? 'object',
          properties: (schema.properties as Record<string, unknown>) ?? {},
          required: (schema.required as string[]) ?? [],
          additionalProperties: schema.additionalProperties ?? false,
        }
      : { type: 'object' as const, properties: {} };

    tools.push({
      name: toolName,
      description: TOOL_DESCRIPTIONS[toolName] ?? `Granveo tool: ${toolName}`,
      inputSchema,
      riskTier: riskTier as string,
      isWrite: isWriteTool(toolName),
      isUi: isUiTool(toolName),
      annotations: buildToolAnnotations(toolName, riskTier as string),
    });
  }

  tools.sort((a, b) => a.name.localeCompare(b.name));

  return tools;
}

export function getToolByName(name: string): ToolDefinition | undefined {
  return buildToolRegistry().find((t) => t.name === name);
}

export function listToolNames(): string[] {
  return buildToolRegistry().map((t) => t.name);
}
