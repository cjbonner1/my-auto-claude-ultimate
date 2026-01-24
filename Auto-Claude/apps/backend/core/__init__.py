"""Core module for Auto-Claude backend.

This module provides core functionality including the client wrapper
with hook integration for tool execution, and authentication utilities.
"""

from __future__ import annotations

from .auth import OAuthExpiredError, create_oauth_error_from_response, is_oauth_error

__all__ = [
    "HookEnabledClient",
    "ToolExecutionResult",
    "create_hook_enabled_client",
    "execute_tool_with_hooks",
    "OAuthExpiredError",
    "is_oauth_error",
    "create_oauth_error_from_response",
]
