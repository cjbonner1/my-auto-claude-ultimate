"""Hook runner for pre/post tool execution and session lifecycle events.

This module provides the HookRunner class for executing configured hooks
at various points in the agent lifecycle:
- PreToolUse: Before tool execution (can block execution)
- PostToolUse: After tool execution
- Stop: At session end

All hooks are executed asynchronously with configurable timeouts.
"""

from __future__ import annotations

import asyncio
import fnmatch
import json
import logging
import re
import sys
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional, Protocol, Union

# Configure logging to stderr to avoid stdout contamination in MCP STDIO servers
logger = logging.getLogger(__name__)
logger.addHandler(logging.StreamHandler(sys.stderr))


class HookType(Enum):
    """Types of hooks that can be executed.

    Attributes:
        PRE_TOOL_USE: Runs before tool execution, can block the tool
        POST_TOOL_USE: Runs after tool execution
        STOP: Runs at session end
    """

    PRE_TOOL_USE = "PreToolUse"
    POST_TOOL_USE = "PostToolUse"
    STOP = "Stop"


class HookAction(Enum):
    """Actions that a hook can take.

    Attributes:
        ALLOW: Allow tool execution to proceed
        BLOCK: Block tool execution (PreToolUse only)
        LOG: Log information only
        LOG_WARNING: Log a warning message
        MODIFY: Modify the tool input/output
    """

    ALLOW = "allow"
    BLOCK = "block"
    LOG = "log"
    LOG_WARNING = "log_warning"
    MODIFY = "modify"


class HookContext(Protocol):
    """Protocol for hook context provided by Claude Agent SDK.

    Attributes:
        signal: Abort signal support for the hook
    """

    @property
    def signal(self) -> Any:
        """Abort signal for hook execution."""
        ...


@dataclass
class SimpleHookContext:
    """Simple implementation of HookContext for standalone usage.

    Attributes:
        signal: Abort signal (None by default)
        session_data: Additional session data passed to hooks
    """

    signal: Any = None
    session_data: dict[str, Any] = field(default_factory=dict)


@dataclass
class HookConfig:
    """Configuration for a single hook.

    Attributes:
        id: Unique identifier for the hook
        name: Human-readable name
        description: Description of what the hook does
        enabled: Whether the hook is active
        priority: Execution priority (higher = earlier)
        handler: Path to the handler function (e.g., 'handlers.pre_tool.block_dangerous')
        timeout_ms: Timeout in milliseconds
        match_rules: Rules for matching when the hook should run
        action: The action type for this hook
        block_message: Message to show when blocking (PreToolUse only)
        warning_message: Message to log as warning
    """

    id: str
    name: str
    description: str = ""
    enabled: bool = True
    priority: int = 0
    handler: str = ""
    timeout_ms: int = 30000
    match_rules: dict[str, Any] = field(default_factory=dict)
    action: HookAction = HookAction.ALLOW
    block_message: str = ""
    warning_message: str = ""


@dataclass
class HookResult:
    """Result from executing a hook.

    Attributes:
        hook_id: The ID of the hook that ran
        success: Whether the hook executed successfully
        action: The action taken by the hook
        modified_data: Any modified input/output data
        message: Message from the hook (block/warning message)
        execution_time_ms: How long the hook took to execute
        error: Error message if the hook failed
    """

    hook_id: str
    success: bool = True
    action: HookAction = HookAction.ALLOW
    modified_data: dict[str, Any] | None = None
    message: str = ""
    execution_time_ms: float = 0.0
    error: str = ""


# Type alias for async hook callback
HookCallback = Callable[
    [dict[str, Any], Optional[str], HookContext], Awaitable[dict[str, Any]]
]


def _get_config_dir(backend_dir: Path | None = None) -> Path:
    """Get the config directory path.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        Path to the config directory
    """
    if backend_dir is None:
        backend_dir = Path(__file__).parent.parent
    return backend_dir / "config"


def _load_hooks_config(backend_dir: Path | None = None) -> dict[str, Any]:
    """Load hooks configuration from hooks.json.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        The hooks configuration, or empty dict on error
    """
    config_path = _get_config_dir(backend_dir) / "hooks.json"
    if config_path.exists():
        try:
            with open(config_path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logger.warning(f"Failed to load hooks.json: {e}")
    return {}


def _parse_hook_config(hook_data: dict[str, Any]) -> HookConfig:
    """Parse a hook configuration dict into a HookConfig object.

    Args:
        hook_data: Raw hook configuration from JSON

    Returns:
        Parsed HookConfig object
    """
    action_str = hook_data.get("action", "allow")
    try:
        action = HookAction(action_str)
    except ValueError:
        action = HookAction.ALLOW

    return HookConfig(
        id=hook_data.get("id", ""),
        name=hook_data.get("name", ""),
        description=hook_data.get("description", ""),
        enabled=hook_data.get("enabled", True),
        priority=hook_data.get("priority", 0),
        handler=hook_data.get("handler", ""),
        timeout_ms=hook_data.get("timeout_ms", 30000),
        match_rules=hook_data.get("match_rules", {}),
        action=action,
        block_message=hook_data.get("block_message", ""),
        warning_message=hook_data.get("warning_message", ""),
    )


class HookMatcher:
    """Matches hooks based on tool name and input patterns."""

    @staticmethod
    def matches_tool_name(match_rules: dict[str, Any], tool_name: str | None) -> bool:
        """Check if a hook should run for a given tool name.

        Args:
            match_rules: The hook's match rules configuration
            tool_name: The name of the tool being executed

        Returns:
            True if the hook should run for this tool
        """
        tool_names = match_rules.get("tool_names", [])
        if not tool_names:
            return True  # No restriction means all tools match

        if "*" in tool_names:
            return True

        if tool_name is None:
            return False

        return tool_name in tool_names

    @staticmethod
    def matches_command_patterns(
        match_rules: dict[str, Any], tool_input: dict[str, Any]
    ) -> bool:
        """Check if tool input matches command patterns.

        Args:
            match_rules: The hook's match rules configuration
            tool_input: The input being passed to the tool

        Returns:
            True if the input matches any command pattern
        """
        patterns = match_rules.get("command_patterns", [])
        if not patterns:
            return True  # No patterns means always match if tool matches

        # Get command from tool input (Bash tool uses 'command' key)
        command = tool_input.get("command", "")
        if not command:
            return False

        for pattern in patterns:
            # Check if pattern appears anywhere in command
            if pattern in command:
                return True
            # Also try regex match
            try:
                if re.search(re.escape(pattern), command):
                    return True
            except re.error:
                pass

        return False

    @staticmethod
    def matches_file_patterns(
        match_rules: dict[str, Any], tool_input: dict[str, Any]
    ) -> bool:
        """Check if tool input matches file patterns.

        Args:
            match_rules: The hook's match rules configuration
            tool_input: The input being passed to the tool

        Returns:
            True if the input matches any file pattern
        """
        patterns = match_rules.get("file_patterns", [])
        if not patterns:
            return True  # No patterns means always match if tool matches

        # Get file path from tool input (Edit/Write tools use 'file_path' key)
        file_path = tool_input.get("file_path", "")
        if not file_path:
            return False

        for pattern in patterns:
            if fnmatch.fnmatch(file_path, pattern):
                return True
            # Also check just the filename
            if fnmatch.fnmatch(Path(file_path).name, pattern):
                return True

        return False

    @staticmethod
    def matches_error_condition(
        match_rules: dict[str, Any], tool_output: dict[str, Any]
    ) -> bool:
        """Check if hook should run based on error condition.

        Args:
            match_rules: The hook's match rules configuration
            tool_output: The output from the tool

        Returns:
            True if the hook should run based on error condition
        """
        on_error_only = match_rules.get("on_error_only", False)
        if not on_error_only:
            return True  # Run regardless of error state

        # Check if output contains error indicators
        has_error = False
        if isinstance(tool_output, dict):
            has_error = (
                tool_output.get("error")
                or tool_output.get("is_error")
                or "error" in str(tool_output.get("content", "")).lower()
            )

        return has_error

    @classmethod
    def should_run_hook(
        cls,
        hook: HookConfig,
        tool_name: str | None,
        tool_input: dict[str, Any],
        tool_output: dict[str, Any] | None = None,
    ) -> bool:
        """Determine if a hook should run based on all matching criteria.

        Args:
            hook: The hook configuration
            tool_name: The name of the tool being executed
            tool_input: The input being passed to the tool
            tool_output: The output from the tool (for PostToolUse hooks)

        Returns:
            True if the hook should run
        """
        if not hook.enabled:
            return False

        match_rules = hook.match_rules
        match_type = match_rules.get("match_type", "any")

        # Check tool name match
        tool_matches = cls.matches_tool_name(match_rules, tool_name)

        # Check command patterns (if defined)
        command_matches = cls.matches_command_patterns(match_rules, tool_input)

        # Check file patterns (if defined)
        file_matches = cls.matches_file_patterns(match_rules, tool_input)

        # Check error condition (for PostToolUse)
        error_matches = True
        if tool_output is not None:
            error_matches = cls.matches_error_condition(match_rules, tool_output)

        # Combine based on match_type
        if match_type == "all":
            # Tool must match, and all defined patterns must match
            if not tool_matches:
                return False
            if match_rules.get("command_patterns") and not command_matches:
                return False
            if match_rules.get("file_patterns") and not file_matches:
                return False
            if not error_matches:
                return False
            return True
        else:  # "any" - default
            # Tool must match, and any defined pattern can match
            if not tool_matches:
                return False
            if not error_matches:
                return False
            # If patterns are defined, at least one must match
            has_patterns = match_rules.get("command_patterns") or match_rules.get(
                "file_patterns"
            )
            if has_patterns:
                return command_matches or file_matches
            return True


class HookRunner:
    """Executes hooks at various points in the agent lifecycle.

    The HookRunner loads hook configurations from hooks.json and executes
    matching hooks with proper timeout handling and error recovery.

    Example:
        >>> runner = HookRunner()
        >>> result = await runner.run_pre_tool_use_hooks(
        ...     tool_name="Bash",
        ...     tool_input={"command": "rm -rf /tmp/test"},
        ...     context=SimpleHookContext()
        ... )
        >>> if result.action == HookAction.BLOCK:
        ...     print(f"Blocked: {result.message}")
    """

    def __init__(
        self,
        backend_dir: Path | None = None,
        execution_context: str | None = None,
    ) -> None:
        """Initialize the HookRunner.

        Args:
            backend_dir: Optional explicit backend directory path
            execution_context: Optional context name (e.g., 'yolo_mode', 'focus_mode')
                              to enable/disable specific hooks
        """
        self._backend_dir = backend_dir
        self._execution_context = execution_context
        self._config = _load_hooks_config(backend_dir)
        self._hooks: dict[HookType, list[HookConfig]] = {
            HookType.PRE_TOOL_USE: [],
            HookType.POST_TOOL_USE: [],
            HookType.STOP: [],
        }
        self._custom_handlers: dict[str, HookCallback] = {}
        self._load_hooks()

    def _load_hooks(self) -> None:
        """Load and parse hooks from configuration."""
        hooks_data = self._config.get("hooks", {})
        contexts = self._config.get("contexts", {})

        # Get disabled hooks for current context
        disabled_hooks: set[str] = set()
        if self._execution_context and self._execution_context in contexts:
            context_config = contexts[self._execution_context]
            disabled_hooks = set(context_config.get("disabled_hooks", []))

        for hook_type in HookType:
            hook_list = hooks_data.get(hook_type.value, [])
            parsed_hooks = []

            for hook_data in hook_list:
                hook = _parse_hook_config(hook_data)

                # Skip disabled hooks for current context
                if hook.id in disabled_hooks:
                    continue

                parsed_hooks.append(hook)

            # Sort by priority (higher priority first)
            parsed_hooks.sort(key=lambda h: h.priority, reverse=True)
            self._hooks[hook_type] = parsed_hooks

    @property
    def global_settings(self) -> dict[str, Any]:
        """Get global hook settings.

        Returns:
            Dictionary of global settings from hooks.json
        """
        return self._config.get("global_settings", {})

    @property
    def default_timeout_ms(self) -> int:
        """Get the default timeout for hooks in milliseconds.

        Returns:
            Default timeout value
        """
        return self.global_settings.get("default_timeout_ms", 30000)

    @property
    def continue_on_error(self) -> bool:
        """Check if execution should continue when a hook errors.

        Returns:
            True if hook errors should not stop execution
        """
        return self.global_settings.get("continue_on_error", True)

    @property
    def log_hook_execution(self) -> bool:
        """Check if hook execution should be logged.

        Returns:
            True if hook execution should be logged
        """
        return self.global_settings.get("log_hook_execution", True)

    def register_handler(self, handler_path: str, callback: HookCallback) -> None:
        """Register a custom hook handler callback.

        Args:
            handler_path: The handler path as specified in hooks.json
            callback: The async callback function to execute

        Example:
            >>> async def my_handler(input, tool_name, ctx):
            ...     return input
            >>> runner.register_handler("custom.my_handler", my_handler)
        """
        self._custom_handlers[handler_path] = callback

    def get_hooks(self, hook_type: HookType) -> list[HookConfig]:
        """Get all hooks of a specific type.

        Args:
            hook_type: The type of hooks to retrieve

        Returns:
            List of HookConfig objects sorted by priority
        """
        return self._hooks.get(hook_type, [])

    async def _execute_hook(
        self,
        hook: HookConfig,
        data: dict[str, Any],
        tool_name: str | None,
        context: HookContext,
    ) -> HookResult:
        """Execute a single hook with timeout handling.

        Args:
            hook: The hook configuration
            data: The input/output data to pass to the hook
            tool_name: The name of the tool being executed
            context: The hook context

        Returns:
            HookResult with execution details
        """
        start_time = time.time()
        timeout_seconds = hook.timeout_ms / 1000.0

        try:
            # Check if we have a custom handler registered
            if hook.handler in self._custom_handlers:
                handler = self._custom_handlers[hook.handler]

                # Execute with timeout
                result_data = await asyncio.wait_for(
                    handler(data, tool_name, context), timeout=timeout_seconds
                )

                execution_time = (time.time() - start_time) * 1000
                return HookResult(
                    hook_id=hook.id,
                    success=True,
                    action=hook.action,
                    modified_data=result_data,
                    message=hook.block_message or hook.warning_message,
                    execution_time_ms=execution_time,
                )

            # No custom handler - use default behavior based on action
            execution_time = (time.time() - start_time) * 1000

            if hook.action == HookAction.BLOCK:
                return HookResult(
                    hook_id=hook.id,
                    success=True,
                    action=HookAction.BLOCK,
                    message=hook.block_message,
                    execution_time_ms=execution_time,
                )
            elif hook.action == HookAction.LOG_WARNING:
                if self.log_hook_execution:
                    logger.warning(f"[{hook.name}] {hook.warning_message}")
                return HookResult(
                    hook_id=hook.id,
                    success=True,
                    action=HookAction.LOG_WARNING,
                    message=hook.warning_message,
                    execution_time_ms=execution_time,
                )
            elif hook.action == HookAction.LOG:
                if self.log_hook_execution:
                    logger.info(f"[{hook.name}] Tool: {tool_name}, Input: {data}")
                return HookResult(
                    hook_id=hook.id,
                    success=True,
                    action=HookAction.LOG,
                    execution_time_ms=execution_time,
                )
            else:
                return HookResult(
                    hook_id=hook.id,
                    success=True,
                    action=HookAction.ALLOW,
                    modified_data=data,
                    execution_time_ms=execution_time,
                )

        except asyncio.TimeoutError:
            execution_time = (time.time() - start_time) * 1000
            logger.warning(f"Hook '{hook.id}' timed out after {hook.timeout_ms}ms")
            return HookResult(
                hook_id=hook.id,
                success=False,
                action=HookAction.ALLOW,  # Allow on timeout
                execution_time_ms=execution_time,
                error=f"Hook timed out after {hook.timeout_ms}ms",
            )
        except Exception as e:
            execution_time = (time.time() - start_time) * 1000
            logger.error(f"Hook '{hook.id}' failed with error: {e}")
            return HookResult(
                hook_id=hook.id,
                success=False,
                action=HookAction.ALLOW,  # Allow on error
                execution_time_ms=execution_time,
                error=str(e),
            )

    async def run_pre_tool_use_hooks(
        self,
        tool_name: str | None,
        tool_input: dict[str, Any],
        context: HookContext | None = None,
    ) -> HookResult:
        """Run all matching PreToolUse hooks.

        PreToolUse hooks run before tool execution and can:
        - Block the tool from executing
        - Modify the tool input
        - Log information

        Args:
            tool_name: The name of the tool being executed
            tool_input: The input parameters for the tool
            context: Optional hook context

        Returns:
            HookResult with the final action and modified input
        """
        if context is None:
            context = SimpleHookContext()

        hooks = self.get_hooks(HookType.PRE_TOOL_USE)
        current_input = tool_input.copy()

        for hook in hooks:
            if not HookMatcher.should_run_hook(hook, tool_name, current_input):
                continue

            result = await self._execute_hook(hook, current_input, tool_name, context)

            # If any hook blocks, return immediately
            if result.action == HookAction.BLOCK:
                if self.log_hook_execution:
                    logger.info(f"Tool '{tool_name}' blocked by hook '{hook.id}'")
                return result

            # Apply any modifications
            if result.modified_data is not None:
                current_input = result.modified_data

            # Stop on error if configured
            if not result.success and not self.continue_on_error:
                return result

        # All hooks passed, return allow with final input
        return HookResult(
            hook_id="aggregate",
            success=True,
            action=HookAction.ALLOW,
            modified_data=current_input,
        )

    async def run_post_tool_use_hooks(
        self,
        tool_name: str | None,
        tool_input: dict[str, Any],
        tool_output: dict[str, Any],
        context: HookContext | None = None,
    ) -> HookResult:
        """Run all matching PostToolUse hooks.

        PostToolUse hooks run after tool execution and can:
        - Modify the tool output
        - Log information
        - Track metrics

        Args:
            tool_name: The name of the tool that executed
            tool_input: The input parameters that were used
            tool_output: The output from the tool
            context: Optional hook context

        Returns:
            HookResult with the final modified output
        """
        if context is None:
            context = SimpleHookContext()

        hooks = self.get_hooks(HookType.POST_TOOL_USE)
        current_output = tool_output.copy()

        for hook in hooks:
            if not HookMatcher.should_run_hook(
                hook, tool_name, tool_input, tool_output=current_output
            ):
                continue

            # Pass both input and output to the hook
            hook_data = {"input": tool_input, "output": current_output}
            result = await self._execute_hook(hook, hook_data, tool_name, context)

            # Apply any modifications to output
            if result.modified_data is not None and "output" in result.modified_data:
                current_output = result.modified_data["output"]

            # Stop on error if configured
            if not result.success and not self.continue_on_error:
                return result

        # Return final output
        return HookResult(
            hook_id="aggregate",
            success=True,
            action=HookAction.ALLOW,
            modified_data=current_output,
        )

    async def run_stop_hooks(
        self,
        session_data: dict[str, Any] | None = None,
        context: HookContext | None = None,
    ) -> list[HookResult]:
        """Run all Stop hooks at session end.

        Stop hooks run when the agent session ends and can:
        - Generate session summaries
        - Clean up temporary files
        - Report metrics
        - Persist state

        Args:
            session_data: Optional session data to pass to hooks
            context: Optional hook context

        Returns:
            List of HookResult from each hook
        """
        if context is None:
            context = SimpleHookContext(session_data=session_data or {})

        hooks = self.get_hooks(HookType.STOP)
        results: list[HookResult] = []

        for hook in hooks:
            if not hook.enabled:
                continue

            result = await self._execute_hook(
                hook, session_data or {}, None, context
            )
            results.append(result)

            # Stop on error if configured
            if not result.success and not self.continue_on_error:
                break

        return results

    def get_hook_status(self) -> dict[str, Any]:
        """Get status information about loaded hooks.

        Returns:
            Dictionary with hook counts and configuration summary
        """
        return {
            "enabled": self.global_settings.get("enabled", True),
            "execution_context": self._execution_context,
            "default_timeout_ms": self.default_timeout_ms,
            "continue_on_error": self.continue_on_error,
            "hooks": {
                "pre_tool_use": len(self._hooks[HookType.PRE_TOOL_USE]),
                "post_tool_use": len(self._hooks[HookType.POST_TOOL_USE]),
                "stop": len(self._hooks[HookType.STOP]),
            },
            "registered_handlers": list(self._custom_handlers.keys()),
        }


def list_configured_hooks(backend_dir: Path | None = None) -> list[dict[str, Any]]:
    """List all configured hooks with their metadata.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        List of hook metadata dicts
    """
    config = _load_hooks_config(backend_dir)
    hooks_data = config.get("hooks", {})

    result = []
    for hook_type in ["PreToolUse", "PostToolUse", "Stop"]:
        for hook in hooks_data.get(hook_type, []):
            result.append(
                {
                    "type": hook_type,
                    "id": hook.get("id", ""),
                    "name": hook.get("name", ""),
                    "description": hook.get("description", ""),
                    "enabled": hook.get("enabled", True),
                    "priority": hook.get("priority", 0),
                    "action": hook.get("action", "allow"),
                }
            )

    return result


# Module-level convenience functions for quick access


async def run_pre_tool_hooks(
    tool_name: str | None,
    tool_input: dict[str, Any],
    execution_context: str | None = None,
) -> HookResult:
    """Convenience function to run PreToolUse hooks.

    Args:
        tool_name: The name of the tool being executed
        tool_input: The input parameters for the tool
        execution_context: Optional execution context name

    Returns:
        HookResult with action and potentially modified input
    """
    runner = HookRunner(execution_context=execution_context)
    return await runner.run_pre_tool_use_hooks(tool_name, tool_input)


async def run_post_tool_hooks(
    tool_name: str | None,
    tool_input: dict[str, Any],
    tool_output: dict[str, Any],
    execution_context: str | None = None,
) -> HookResult:
    """Convenience function to run PostToolUse hooks.

    Args:
        tool_name: The name of the tool that executed
        tool_input: The input parameters that were used
        tool_output: The output from the tool
        execution_context: Optional execution context name

    Returns:
        HookResult with potentially modified output
    """
    runner = HookRunner(execution_context=execution_context)
    return await runner.run_post_tool_use_hooks(tool_name, tool_input, tool_output)


async def run_session_stop_hooks(
    session_data: dict[str, Any] | None = None,
    execution_context: str | None = None,
) -> list[HookResult]:
    """Convenience function to run Stop hooks.

    Args:
        session_data: Optional session data to pass to hooks
        execution_context: Optional execution context name

    Returns:
        List of HookResult from each stop hook
    """
    runner = HookRunner(execution_context=execution_context)
    return await runner.run_stop_hooks(session_data)
