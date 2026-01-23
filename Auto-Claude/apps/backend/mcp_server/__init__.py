"""MCP (Model Context Protocol) server package for Auto-Claude backend.

This package provides MCP server management functionality including:
- Loading and configuring MCP server definitions
- Managing MCP server lifecycle
- Integrating MCP tools with Claude Code agents
- Skills CRUD operations via skills_mcp module
- Inter-agent communication via agent_mcp module
"""

from __future__ import annotations

from .agent_mcp import (
    add_finding,
    agent_get_messages,
    agent_send_message,
    get_findings,
    query_architecture,
    record_architecture_decision,
    update_finding_status,
)
from .skills_mcp import (
    skill_create,
    skill_delete,
    skill_list,
    skill_read,
    skill_update,
)

__all__: list[str] = [
    # Skills MCP tools
    "skill_list",
    "skill_read",
    "skill_create",
    "skill_update",
    "skill_delete",
    # Agent MCP tools
    "agent_send_message",
    "agent_get_messages",
    "record_architecture_decision",
    "query_architecture",
    "add_finding",
    "get_findings",
    "update_finding_status",
]
