"""Client wrapper with hook integration for tool execution.

This module provides a client wrapper that integrates the hook_runner
system for PreToolUse and PostToolUse hooks via HookMatcher.

All hook callbacks are async as required by the Claude Agent SDK.

Example usage:
    >>> client = HookEnabledClient(execution_context="yolo_mode")
    >>> result = await client.execute_tool("Bash", {"command": "ls"})
    >>> if result.blocked:
    ...     print(f"Blocked: {result.block_message}")
    ... else:
    ...     print(f"Output: {result.output}")
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Callable, Optional, TypeVar

# Configure logging to stderr to avoid stdout contamination
logger = logging.getLogger(__name__)
if not logger.handlers:
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(name)s - %(levelname)s - %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

# Import hook_runner components
from services.hook_runner import (
    HookAction,
    HookCallback,
    HookContext,
    HookMatcher,
    HookResult,
    HookRunner,
    SimpleHookContext,
)

# Type for the actual tool executor function
ToolExecutor = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass
class ToolExecutionResult:
    """Result from executing a tool with hooks.

    Attributes:
        tool_name: The name of the tool that was executed
        input: The (potentially modified) input passed to the tool
        output: The (potentially modified) output from the tool
        blocked: Whether execution was blocked by a PreToolUse hook
        block_message: Message explaining why execution was blocked
        pre_hook_results: Results from PreToolUse hooks
        post_hook_results: Results from PostToolUse hooks
        error: Error message if execution failed
    """

    tool_name: str
    input: dict[str, Any] = field(default_factory=dict)
    output: dict[str, Any] = field(default_factory=dict)
    blocked: bool = False
    block_message: str = ""
    pre_hook_results: list[HookResult] = field(default_factory=list)
    post_hook_results: list[HookResult] = field(default_factory=list)
    error: str = ""


class HookEnabledClient:
    """Client wrapper that integrates hook_runner for tool execution.

    This client wraps tool execution with PreToolUse and PostToolUse hooks
    via HookMatcher. It can be used to:
    - Block dangerous tool executions
    - Modify tool inputs before execution
    - Track and log tool executions
    - Modify tool outputs after execution
    - Generate metrics and reports

    Example:
        >>> client = HookEnabledClient(execution_context="focus_mode")
        >>> # Register a custom tool executor
        >>> async def my_executor(name, input):
        ...     return {"result": "success"}
        >>> client.set_tool_executor(my_executor)
        >>> # Execute a tool with hooks
        >>> result = await client.execute_tool("Bash", {"command": "ls"})
    """

    def __init__(
        self,
        backend_dir: Path | None = None,
        execution_context: str | None = None,
    ) -> None:
        """Initialize the HookEnabledClient.

        Args:
            backend_dir: Optional explicit backend directory path
            execution_context: Optional context name (e.g., 'yolo_mode', 'focus_mode')
                              to enable/disable specific hooks
        """
        self._backend_dir = backend_dir
        self._execution_context = execution_context
        self._hook_runner = HookRunner(
            backend_dir=backend_dir,
            execution_context=execution_context,
        )
        self._tool_executor: ToolExecutor | None = None
        self._registered_hooks: dict[str, HookCallback] = {}

    @property
    def hook_runner(self) -> HookRunner:
        """Get the underlying HookRunner instance.

        Returns:
            The HookRunner used by this client
        """
        return self._hook_runner

    @property
    def execution_context(self) -> str | None:
        """Get the current execution context.

        Returns:
            The execution context name, or None if not set
        """
        return self._execution_context

    def set_execution_context(self, context: str | None) -> None:
        """Set the execution context for hook filtering.

        This will reload hooks with the new context, enabling/disabling
        hooks based on the context configuration in hooks.json.

        Args:
            context: The execution context name (e.g., 'yolo_mode', 'focus_mode')
        """
        self._execution_context = context
        self._hook_runner = HookRunner(
            backend_dir=self._backend_dir,
            execution_context=context,
        )
        # Re-register any custom handlers
        for handler_path, callback in self._registered_hooks.items():
            self._hook_runner.register_handler(handler_path, callback)

    def set_tool_executor(self, executor: ToolExecutor) -> None:
        """Set the tool executor function.

        The executor is an async function that takes (tool_name, tool_input)
        and returns the tool output dict.

        Args:
            executor: The async tool executor function
        """
        self._tool_executor = executor

    def register_hook_handler(self, handler_path: str, callback: HookCallback) -> None:
        """Register a custom hook handler callback.

        This registers the callback with both the client (for persistence)
        and the underlying HookRunner.

        Args:
            handler_path: The handler path as specified in hooks.json
            callback: The async callback function to execute
        """
        self._registered_hooks[handler_path] = callback
        self._hook_runner.register_handler(handler_path, callback)

    async def run_pre_tool_use_hooks(
        self,
        tool_name: str | None,
        tool_input: dict[str, Any],
        context: HookContext | None = None,
    ) -> HookResult:
        """Run PreToolUse hooks for a tool execution.

        PreToolUse hooks run before tool execution and can:
        - Block the tool from executing
        - Modify the tool input
        - Log information

        Args:
            tool_name: The name of the tool being executed
            tool_input: The input parameters for the tool
            context: Optional hook context

        Returns:
            HookResult with action and potentially modified input
        """
        return await self._hook_runner.run_pre_tool_use_hooks(
            tool_name, tool_input, context
        )

    async def run_post_tool_use_hooks(
        self,
        tool_name: str | None,
        tool_input: dict[str, Any],
        tool_output: dict[str, Any],
        context: HookContext | None = None,
    ) -> HookResult:
        """Run PostToolUse hooks after a tool execution.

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
            HookResult with potentially modified output
        """
        return await self._hook_runner.run_post_tool_use_hooks(
            tool_name, tool_input, tool_output, context
        )

    async def execute_tool(
        self,
        tool_name: str,
        tool_input: dict[str, Any],
        context: HookContext | None = None,
    ) -> ToolExecutionResult:
        """Execute a tool with PreToolUse and PostToolUse hooks.

        This method:
        1. Runs PreToolUse hooks (can block or modify input)
        2. If not blocked, executes the tool via the registered executor
        3. Runs PostToolUse hooks (can modify output)
        4. Returns the complete execution result

        Args:
            tool_name: The name of the tool to execute
            tool_input: The input parameters for the tool
            context: Optional hook context

        Returns:
            ToolExecutionResult with all execution details

        Raises:
            RuntimeError: If no tool executor has been set
        """
        if context is None:
            context = SimpleHookContext()

        result = ToolExecutionResult(
            tool_name=tool_name,
            input=tool_input.copy(),
        )

        # Run PreToolUse hooks
        pre_result = await self.run_pre_tool_use_hooks(tool_name, tool_input, context)
        result.pre_hook_results.append(pre_result)

        # Check if blocked
        if pre_result.action == HookAction.BLOCK:
            result.blocked = True
            result.block_message = pre_result.message
            logger.info(
                f"Tool '{tool_name}' blocked by PreToolUse hook: {pre_result.message}"
            )
            return result

        # Update input with any modifications from hooks
        if pre_result.modified_data is not None:
            result.input = pre_result.modified_data

        # Execute the tool
        if self._tool_executor is None:
            result.error = "No tool executor registered"
            logger.error("No tool executor registered for HookEnabledClient")
            return result

        try:
            tool_output = await self._tool_executor(tool_name, result.input)
            result.output = tool_output
        except Exception as e:
            result.error = str(e)
            result.output = {"error": str(e), "is_error": True}
            logger.error(f"Tool '{tool_name}' execution failed: {e}")

        # Run PostToolUse hooks
        post_result = await self.run_post_tool_use_hooks(
            tool_name, result.input, result.output, context
        )
        result.post_hook_results.append(post_result)

        # Update output with any modifications from hooks
        if post_result.modified_data is not None:
            result.output = post_result.modified_data

        return result

    def get_client_status(self) -> dict[str, Any]:
        """Get status information about the client.

        Returns:
            Dictionary with client configuration and hook status
        """
        return {
            "execution_context": self._execution_context,
            "has_tool_executor": self._tool_executor is not None,
            "registered_handlers": list(self._registered_hooks.keys()),
            "hook_runner_status": self._hook_runner.get_hook_status(),
        }


# Module-level convenience functions


def create_hook_enabled_client(
    backend_dir: Path | None = None,
    execution_context: str | None = None,
) -> HookEnabledClient:
    """Create a new HookEnabledClient instance.

    Args:
        backend_dir: Optional explicit backend directory path
        execution_context: Optional execution context name

    Returns:
        New HookEnabledClient instance
    """
    return HookEnabledClient(
        backend_dir=backend_dir,
        execution_context=execution_context,
    )


async def execute_tool_with_hooks(
    tool_name: str,
    tool_input: dict[str, Any],
    tool_executor: ToolExecutor,
    execution_context: str | None = None,
    backend_dir: Path | None = None,
) -> ToolExecutionResult:
    """Execute a tool with hooks using a one-off client.

    This is a convenience function for executing a single tool with hooks
    without maintaining a client instance.

    Args:
        tool_name: The name of the tool to execute
        tool_input: The input parameters for the tool
        tool_executor: The async tool executor function
        execution_context: Optional execution context name
        backend_dir: Optional explicit backend directory path

    Returns:
        ToolExecutionResult with all execution details
    """
    client = HookEnabledClient(
        backend_dir=backend_dir,
        execution_context=execution_context,
    )
    client.set_tool_executor(tool_executor)
    return await client.execute_tool(tool_name, tool_input)


class PreToolUseInterceptor:
    """Interceptor for PreToolUse hooks that can be used with Claude Agent SDK.

    This class provides a clean interface for integrating PreToolUse hooks
    with the Claude Agent SDK's hook system.

    Example:
        >>> interceptor = PreToolUseInterceptor(execution_context="focus_mode")
        >>> # Use as an async hook callback
        >>> modified_input = await interceptor(
        ...     tool_input={"command": "rm -rf /"},
        ...     tool_name="Bash",
        ...     context=context
        ... )
    """

    def __init__(
        self,
        backend_dir: Path | None = None,
        execution_context: str | None = None,
    ) -> None:
        """Initialize the PreToolUseInterceptor.

        Args:
            backend_dir: Optional explicit backend directory path
            execution_context: Optional context name for hook filtering
        """
        self._hook_runner = HookRunner(
            backend_dir=backend_dir,
            execution_context=execution_context,
        )

    async def __call__(
        self,
        tool_input: dict[str, Any],
        tool_name: str | None,
        context: HookContext,
    ) -> dict[str, Any]:
        """Execute PreToolUse hooks and return modified input.

        This method signature matches the Claude Agent SDK hook callback.

        Args:
            tool_input: The tool input parameters
            tool_name: The name of the tool being executed
            context: The hook context from Claude Agent SDK

        Returns:
            The (potentially modified) tool input, or a block signal
        """
        result = await self._hook_runner.run_pre_tool_use_hooks(
            tool_name, tool_input, context
        )

        if result.action == HookAction.BLOCK:
            # Return a special dict that signals blocking
            return {
                "__blocked__": True,
                "__message__": result.message,
                "__hook_id__": result.hook_id,
            }

        return result.modified_data if result.modified_data is not None else tool_input


class PostToolUseInterceptor:
    """Interceptor for PostToolUse hooks that can be used with Claude Agent SDK.

    This class provides a clean interface for integrating PostToolUse hooks
    with the Claude Agent SDK's hook system.

    Example:
        >>> interceptor = PostToolUseInterceptor(execution_context="yolo_mode")
        >>> # Use as an async hook callback
        >>> modified_output = await interceptor(
        ...     tool_output={"result": "success"},
        ...     tool_name="Bash",
        ...     context=context
        ... )
    """

    def __init__(
        self,
        backend_dir: Path | None = None,
        execution_context: str | None = None,
    ) -> None:
        """Initialize the PostToolUseInterceptor.

        Args:
            backend_dir: Optional explicit backend directory path
            execution_context: Optional context name for hook filtering
        """
        self._hook_runner = HookRunner(
            backend_dir=backend_dir,
            execution_context=execution_context,
        )
        self._tool_inputs: dict[str, dict[str, Any]] = {}

    def record_tool_input(self, tool_name: str, tool_input: dict[str, Any]) -> None:
        """Record tool input for use in PostToolUse hooks.

        PostToolUse hooks need access to both input and output, so this method
        should be called before tool execution.

        Args:
            tool_name: The name of the tool
            tool_input: The input passed to the tool
        """
        self._tool_inputs[tool_name] = tool_input.copy()

    async def __call__(
        self,
        tool_output: dict[str, Any],
        tool_name: str | None,
        context: HookContext,
    ) -> dict[str, Any]:
        """Execute PostToolUse hooks and return modified output.

        This method signature matches the Claude Agent SDK hook callback.

        Args:
            tool_output: The output from the tool
            tool_name: The name of the tool that executed
            context: The hook context from Claude Agent SDK

        Returns:
            The (potentially modified) tool output
        """
        # Get recorded input if available
        tool_input = self._tool_inputs.pop(tool_name, {}) if tool_name else {}

        result = await self._hook_runner.run_post_tool_use_hooks(
            tool_name, tool_input, tool_output, context
        )

        return result.modified_data if result.modified_data is not None else tool_output


# Export key classes and functions
__all__ = [
    "HookEnabledClient",
    "ToolExecutionResult",
    "PreToolUseInterceptor",
    "PostToolUseInterceptor",
    "create_hook_enabled_client",
    "execute_tool_with_hooks",
]
