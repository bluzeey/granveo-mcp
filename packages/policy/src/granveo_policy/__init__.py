"""Risk tiers, egress, approval, and budget policy for Granveo.

This package loads policy from a shared JSON config and provides
authoritative enforcement logic for both the MCP edge and domain API.
Per architecture section 6.2 and 12.2.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

POLICY_CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "policy.json"


@dataclass(frozen=True)
class RiskTierDef:
    name: str
    description: str
    examples: list[str]
    required_controls: list[str]


@dataclass(frozen=True)
class ApprovalRequirement:
    requires_approval: bool = False
    requires_idempotency_key: bool = False
    requires_if_match_revision: bool = False
    requires_step_up_scope: bool = False
    requires_explicit_granveo_approval: bool = False
    requires_admin_approval: bool = False
    blocked_by_default: bool = False


@dataclass(frozen=True)
class EgressPolicy:
    allowed_schemes: list[str]
    loopback_http_allowed_in_dev: bool
    blocked_schemes: list[str]
    blocked_cidrs: list[str]
    max_redirects: int
    max_response_size_bytes: int
    max_response_time_seconds: int
    dns_pinning: bool


@dataclass(frozen=True)
class BudgetDef:
    max_wall_time_seconds: int
    max_model_tokens: int
    max_tool_calls: int
    max_external_requests: int
    max_sources: int
    max_cost: float
    currency: str


@dataclass(frozen=True)
class CompositionRule:
    name: str
    description: str
    blocked_when: dict[str, Any]


@dataclass
class ToolCallValidation:
    allowed: bool
    reason: str | None = None
    risk_tier: str | None = None


@lru_cache(maxsize=1)
def _load_config() -> dict[str, Any]:
    return json.loads(POLICY_CONFIG_PATH.read_text())


def get_risk_tier(tool_name: str) -> str | None:
    return _load_config()["tool_risk_map"].get(tool_name)


def get_tool_scopes(tool_name: str) -> list[str]:
    return _load_config()["tool_scopes"].get(tool_name, [])


def get_approval_requirements(risk_tier: str) -> ApprovalRequirement:
    raw = _load_config()["approval_requirements"].get(risk_tier, {})
    return ApprovalRequirement(
        requires_approval=raw.get("requires_approval", False),
        requires_idempotency_key=raw.get("requires_idempotency_key", False),
        requires_if_match_revision=raw.get("requires_if_match_revision", False),
        requires_step_up_scope=raw.get("requires_step_up_scope", False),
        requires_explicit_granveo_approval=raw.get("requires_explicit_granveo_approval", False),
        requires_admin_approval=raw.get("requires_admin_approval", False),
        blocked_by_default=raw.get("blocked_by_default", False),
    )


def is_write_tool(tool_name: str) -> bool:
    return tool_name in _load_config()["write_tools"]


def is_ui_tool(tool_name: str) -> bool:
    return tool_name in _load_config()["ui_tools"]


def get_budget(policy_profile: str) -> BudgetDef:
    budgets = _load_config()["default_budgets"]
    raw = budgets.get(policy_profile, budgets.get("standard_write"))
    return BudgetDef(**raw)


def get_egress_policy() -> EgressPolicy:
    return EgressPolicy(**_load_config()["egress_policy"])


def get_composition_rules() -> list[CompositionRule]:
    return [
        CompositionRule(
            name=r["name"],
            description=r["description"],
            blocked_when=r["blocked_when"],
        )
        for r in _load_config()["composition_rules"]
    ]


def get_all_tool_names() -> list[str]:
    return sorted(_load_config()["tool_risk_map"].keys())


def validate_tool_call(
    tool_name: str,
    args: dict[str, Any],
    granted_scopes: list[str],
) -> ToolCallValidation:
    risk_tier = get_risk_tier(tool_name)
    if risk_tier is None:
        return ToolCallValidation(allowed=False, reason=f"Unknown tool: {tool_name}")

    required_scopes = get_tool_scopes(tool_name)
    missing = [s for s in required_scopes if s not in granted_scopes]
    if missing:
        return ToolCallValidation(
            allowed=False,
            reason=f"Missing required scopes: {', '.join(missing)}",
            risk_tier=risk_tier,
        )

    reqs = get_approval_requirements(risk_tier)
    if reqs.blocked_by_default:
        return ToolCallValidation(
            allowed=False,
            reason=f"Tool {tool_name} is risk tier {risk_tier} and blocked by default",
            risk_tier=risk_tier,
        )

    if is_write_tool(tool_name):
        if reqs.requires_idempotency_key and not args.get("idempotency_key"):
            return ToolCallValidation(
                allowed=False,
                reason="Write tool requires idempotency_key",
                risk_tier=risk_tier,
            )
        if reqs.requires_if_match_revision and args.get("if_match_workspace_revision") is None:
            return ToolCallValidation(
                allowed=False,
                reason="Mutating tool requires if_match_workspace_revision",
                risk_tier=risk_tier,
            )

    return ToolCallValidation(allowed=True, risk_tier=risk_tier)


__all__ = [
    "RiskTierDef",
    "ApprovalRequirement",
    "EgressPolicy",
    "BudgetDef",
    "CompositionRule",
    "ToolCallValidation",
    "get_risk_tier",
    "get_tool_scopes",
    "get_approval_requirements",
    "is_write_tool",
    "is_ui_tool",
    "get_budget",
    "get_egress_policy",
    "get_composition_rules",
    "get_all_tool_names",
    "validate_tool_call",
]
