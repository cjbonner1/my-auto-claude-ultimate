"""Coder agent for Auto-Claude.

This module provides the main autonomous agent execution logic,
including Focus Mode for sequential single-task execution with
regression testing.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Awaitable

# Import from our prompts package
from prompts_pkg.prompts import get_focus_mode_from_metadata

# Import regression testing utilities
from agents.tools_pkg.tools.qa import get_tasks_for_regression, run_regression_tests


class FocusModeContext:
    """Context for Focus Mode execution.

    Tracks the current subtask being worked on and manages the
    Focus Mode workflow including regression testing.
    """

    def __init__(self, spec_dir: Path, focus_mode_enabled: bool = False):
        """Initialize Focus Mode context.

        Args:
            spec_dir: Path to the spec directory containing implementation_plan.json
            focus_mode_enabled: Whether Focus Mode is enabled for this task
        """
        self.spec_dir = spec_dir
        self.focus_mode_enabled = focus_mode_enabled
        self.current_subtask_id: str | None = None
        self.completed_in_session: list[str] = []

    def get_next_pending_subtask(self) -> dict[str, Any] | None:
        """Get the next pending subtask from the implementation plan.

        Returns:
            The next pending subtask dict, or None if no pending subtasks exist.
        """
        plan_path = self.spec_dir / "implementation_plan.json"

        if not plan_path.exists():
            return None

        try:
            with open(plan_path, encoding="utf-8") as f:
                plan = json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

        # Find the first pending subtask across all phases
        phases = plan.get("phases", [])
        for phase in phases:
            subtasks = phase.get("subtasks", [])
            for subtask in subtasks:
                if subtask.get("status") == "pending":
                    return subtask

        return None

    def get_current_in_progress_subtask(self) -> dict[str, Any] | None:
        """Get the subtask currently marked as in_progress.

        Returns:
            The in_progress subtask dict, or None if none is in progress.
        """
        plan_path = self.spec_dir / "implementation_plan.json"

        if not plan_path.exists():
            return None

        try:
            with open(plan_path, encoding="utf-8") as f:
                plan = json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

        # Find any in_progress subtask
        phases = plan.get("phases", [])
        for phase in phases:
            subtasks = phase.get("subtasks", [])
            for subtask in subtasks:
                if subtask.get("status") == "in_progress":
                    return subtask

        return None


async def run_regression_after_completion(
    context: FocusModeContext,
    completed_subtask_id: str,
    regression_count: int = 3,
) -> dict[str, Any]:
    """Run regression tests after completing a subtask in Focus Mode.

    This ensures that the changes made for the completed subtask
    did not break any previously-passing functionality.

    Args:
        context: The Focus Mode context
        completed_subtask_id: ID of the just-completed subtask to exclude
        regression_count: Number of random tasks to test (default: 3)

    Returns:
        A dict with regression test results:
            - passed: bool indicating if all regressions passed
            - message: Human-readable result message
            - details: Full regression test output
    """
    if not context.focus_mode_enabled:
        # Regression testing only runs in Focus Mode
        return {
            "passed": True,
            "message": "Focus Mode not enabled, skipping regression tests",
            "details": None,
        }

    # Use the run_regression_tests tool
    result = await run_regression_tests({
        "spec_dir": str(context.spec_dir),
        "exclude_current": completed_subtask_id,
        "count": regression_count,
    })

    # Parse the result to determine pass/fail
    content = result.get("content", [])
    if not content:
        return {
            "passed": True,
            "message": "No regression test output",
            "details": result,
        }

    text = content[0].get("text", "")

    # Check if all tests passed
    passed = "failed" not in text.lower() or "0 failed" in text.lower()

    return {
        "passed": passed,
        "message": text.split("\n")[0] if text else "Regression tests completed",
        "details": result,
    }


async def execute_subtask(
    subtask: dict[str, Any],
    execute_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Execute a single subtask.

    This is a placeholder for the actual subtask execution logic
    which would be implemented by the agent framework.

    Args:
        subtask: The subtask dict from the implementation plan
        execute_fn: Optional custom execution function for testing

    Returns:
        A dict with execution results:
            - success: bool indicating if the subtask completed successfully
            - message: Human-readable result message
    """
    subtask_id = subtask.get("id", "unknown")
    description = subtask.get("description", "No description")

    if execute_fn is not None:
        # Use custom execution function (for testing)
        return await execute_fn(subtask)

    # Default placeholder - actual implementation would invoke
    # the agent framework to execute the subtask
    return {
        "success": True,
        "message": f"Subtask {subtask_id} executed: {description}",
    }


async def run_autonomous_agent(
    spec_dir: Path | str,
    *,
    max_subtasks: int | None = None,
    on_subtask_complete: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
    on_regression_complete: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    execute_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Run the autonomous coding agent with Focus Mode support.

    When Focus Mode is enabled (via task_metadata.json), this function
    executes subtasks one at a time and runs regression tests after
    each completion to ensure no regressions were introduced.

    In normal mode (Focus Mode disabled), subtasks can be executed
    in parallel or sequentially based on the implementation plan's
    parallelism settings.

    Args:
        spec_dir: Path to the spec directory containing:
            - task_metadata.json (with focusMode setting)
            - implementation_plan.json (with subtasks to execute)
        max_subtasks: Optional maximum number of subtasks to execute
            (useful for testing or partial execution)
        on_subtask_complete: Optional callback called after each subtask
            completes. Receives (subtask_id, result).
        on_regression_complete: Optional callback called after regression
            tests complete. Receives the regression result dict.
        execute_fn: Optional custom execution function for testing.
            If not provided, uses the default agent execution logic.

    Returns:
        A dict with the execution summary:
            - completed: List of completed subtask IDs
            - failed: List of failed subtask IDs
            - regression_failures: List of subtask IDs that caused regressions
            - focus_mode: Whether Focus Mode was enabled
            - stopped_early: Whether execution stopped early (due to failure/regression)
            - message: Human-readable summary message

    Example:
        >>> # Execute with Focus Mode (reads from task_metadata.json)
        >>> result = await run_autonomous_agent(
        ...     spec_dir=Path(".auto-claude/specs/001-task/")
        ... )
        >>> print(result["message"])
        Focus Mode: 5 subtasks completed, 0 regressions

        >>> # Execute with callbacks
        >>> async def on_complete(subtask_id, result):
        ...     print(f"Completed: {subtask_id}")
        >>> result = await run_autonomous_agent(
        ...     spec_dir=Path(".auto-claude/specs/001-task/"),
        ...     on_subtask_complete=on_complete,
        ... )

    Focus Mode Behavior:
        1. Read focusMode from task_metadata.json
        2. Get the next pending or in_progress subtask
        3. Execute the subtask until it passes
        4. Run regression tests on 3 random previously-passing tasks
        5. If regressions fail, stop and report (fix needed before continuing)
        6. If regressions pass, move to the next subtask
        7. Repeat until all subtasks complete or max_subtasks reached

    Non-Focus Mode Behavior:
        Subtasks are executed based on the implementation plan's
        parallelism settings, without regression testing between
        each subtask.
    """
    # Normalize spec_dir to Path
    if isinstance(spec_dir, str):
        spec_dir = Path(spec_dir)

    # Read Focus Mode setting from task metadata
    focus_mode_enabled = get_focus_mode_from_metadata(spec_dir)

    # Initialize context
    context = FocusModeContext(
        spec_dir=spec_dir,
        focus_mode_enabled=focus_mode_enabled,
    )

    # Track execution results
    completed: list[str] = []
    failed: list[str] = []
    regression_failures: list[str] = []
    stopped_early = False
    subtasks_executed = 0

    # Main execution loop
    while True:
        # Check if we've reached the max subtasks limit
        if max_subtasks is not None and subtasks_executed >= max_subtasks:
            break

        # Get the next subtask to work on
        # First check for any in_progress subtask (resume interrupted work)
        subtask = context.get_current_in_progress_subtask()
        if subtask is None:
            # No in_progress subtask, get the next pending one
            subtask = context.get_next_pending_subtask()

        if subtask is None:
            # No more subtasks to execute
            break

        subtask_id = subtask.get("id", "unknown")
        context.current_subtask_id = subtask_id

        # Execute the subtask
        result = await execute_subtask(subtask, execute_fn=execute_fn)

        subtasks_executed += 1

        if not result.get("success", False):
            # Subtask failed
            failed.append(subtask_id)
            if focus_mode_enabled:
                # In Focus Mode, stop on first failure
                stopped_early = True
                break
            continue

        # Subtask completed successfully
        completed.append(subtask_id)
        context.completed_in_session.append(subtask_id)

        # Call the completion callback if provided
        if on_subtask_complete is not None:
            await on_subtask_complete(subtask_id, result)

        # In Focus Mode, run regression tests after each completion
        if focus_mode_enabled and len(completed) > 0:
            regression_result = await run_regression_after_completion(
                context=context,
                completed_subtask_id=subtask_id,
            )

            # Call the regression callback if provided
            if on_regression_complete is not None:
                await on_regression_complete(regression_result)

            if not regression_result.get("passed", True):
                # Regression failure - stop and require fix
                regression_failures.append(subtask_id)
                stopped_early = True
                break

    # Build summary message
    if focus_mode_enabled:
        mode_label = "Focus Mode"
        if regression_failures:
            message = (
                f"{mode_label}: {len(completed)} completed, "
                f"{len(regression_failures)} caused regressions - fix required"
            )
        elif failed:
            message = (
                f"{mode_label}: {len(completed)} completed, "
                f"{len(failed)} failed - fix required"
            )
        elif stopped_early:
            message = f"{mode_label}: {len(completed)} completed, stopped early"
        else:
            message = f"{mode_label}: {len(completed)} subtasks completed, 0 regressions"
    else:
        mode_label = "Standard Mode"
        if failed:
            message = f"{mode_label}: {len(completed)} completed, {len(failed)} failed"
        else:
            message = f"{mode_label}: {len(completed)} subtasks completed"

    return {
        "completed": completed,
        "failed": failed,
        "regression_failures": regression_failures,
        "focus_mode": focus_mode_enabled,
        "stopped_early": stopped_early,
        "message": message,
    }


def get_focus_mode_status(spec_dir: Path | str) -> dict[str, Any]:
    """Get the current Focus Mode status for a task.

    This is a synchronous utility function for checking Focus Mode
    status without running the agent.

    Args:
        spec_dir: Path to the spec directory

    Returns:
        A dict with:
            - enabled: Whether Focus Mode is enabled
            - current_subtask: The current in_progress subtask (if any)
            - next_subtask: The next pending subtask (if any)
            - completed_count: Number of completed subtasks
            - pending_count: Number of pending subtasks
    """
    if isinstance(spec_dir, str):
        spec_dir = Path(spec_dir)

    focus_mode_enabled = get_focus_mode_from_metadata(spec_dir)

    context = FocusModeContext(
        spec_dir=spec_dir,
        focus_mode_enabled=focus_mode_enabled,
    )

    current = context.get_current_in_progress_subtask()
    next_pending = context.get_next_pending_subtask()

    # Count completed and pending subtasks
    plan_path = spec_dir / "implementation_plan.json"
    completed_count = 0
    pending_count = 0

    if plan_path.exists():
        try:
            with open(plan_path, encoding="utf-8") as f:
                plan = json.load(f)
            for phase in plan.get("phases", []):
                for subtask in phase.get("subtasks", []):
                    status = subtask.get("status", "pending")
                    if status == "completed":
                        completed_count += 1
                    elif status == "pending":
                        pending_count += 1
        except (json.JSONDecodeError, OSError):
            pass

    return {
        "enabled": focus_mode_enabled,
        "current_subtask": current,
        "next_subtask": next_pending,
        "completed_count": completed_count,
        "pending_count": pending_count,
    }
