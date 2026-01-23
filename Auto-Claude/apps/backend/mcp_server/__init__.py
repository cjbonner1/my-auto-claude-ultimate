"""MCP (Model Context Protocol) server package for Auto-Claude backend.

This package provides MCP server management functionality including:
- Loading and configuring MCP server definitions
- Managing MCP server lifecycle
- Integrating MCP tools with Claude Code agents
- Skills CRUD operations via skills_mcp module
"""

from __future__ import annotations

from .skills_mcp import (
    skill_create,
    skill_delete,
    skill_list,
    skill_read,
    skill_update,
)

__all__: list[str] = [
    "skill_list",
    "skill_read",
    "skill_create",
    "skill_update",
    "skill_delete",
]
