"""Core module for Auto-Claude backend.

This module provides core functionality including the client wrapper
with hook integration for tool execution.
"""

from __future__ import annotations

__all__ = [
    "HookEnabledClient",
    "ToolExecutionResult",
    "create_hook_enabled_client",
    "execute_tool_with_hooks",
]
