"""Coder agent for Auto-Claude.

This module provides the main autonomous agent execution logic,
including Focus Mode for sequential single-task execution with
regression testing, and YOLO Mode for rapid prototyping with
configurable testing behavior.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable, Awaitable

# Import from our prompts package
from prompts_pkg.prompts import get_focus_mode_from_metadata, get_yolo_mode_from_metadata

# Import regression testing utilities
from agents.tools_pkg.tools.qa import get_tasks_for_regression, run_regression_tests

# Import YOLO mode utilities
from yolo_modes import (
    YoloMode,
    get_effective_yolo_mode,
    should_trigger_review,
    get_yolo_mode_status,
    YOLO_REVIEW_INTERVAL,
    YOLO_STAGED_THRESHOLD,
)

# Import OAuth error handling from core
from core.auth import OAuthExpiredError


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

    def get_task_counts(self) -> tuple[int, int]:
        """Get counts of completed and total subtasks.

        Returns:
            A tuple of (completed_count, total_count)
        """
        plan_path = self.spec_dir / "implementation_plan.json"
        completed_count = 0
        total_count = 0

        if not plan_path.exists():
            return completed_count, total_count

        try:
            with open(plan_path, encoding="utf-8") as f:
                plan = json.load(f)
        except (json.JSONDecodeError, OSError):
            return completed_count, total_count

        for phase in plan.get("phases", []):
            for subtask in phase.get("subtasks", []):
                total_count += 1
                if subtask.get("status") == "completed":
                    completed_count += 1

        return completed_count, total_count


class YoloModeContext:
    """Context for YOLO Mode execution.

    Tracks YOLO mode state and determines testing behavior based on
    mode variant and task progress.

    YOLO Mode Variants:
        - STANDARD: Full testing enabled (default behavior)
        - YOLO: Skip all browser/integration testing
        - YOLO_REVIEW: Skip testing but trigger code review every 5 tasks
        - YOLO_STAGED: Skip testing until 75% completion, then enable full testing
    """

    def __init__(
        self,
        spec_dir: Path,
        yolo_mode: YoloMode = YoloMode.STANDARD,
    ):
        """Initialize YOLO Mode context.

        Args:
            spec_dir: Path to the spec directory containing implementation_plan.json
            yolo_mode: The YOLO mode variant for this task
        """
        self.spec_dir = spec_dir
        self.yolo_mode = yolo_mode
        self.reviews_triggered: list[int] = []  # Task counts when reviews were triggered

    def should_skip_testing(self, completed_count: int, total_count: int) -> bool:
        """Determine if browser/integration testing should be skipped.

        For YOLO and YOLO_REVIEW modes, always skip testing.
        For YOLO_STAGED, skip until 75% completion threshold is reached.
        For STANDARD, never skip testing.

        Args:
            completed_count: Number of completed subtasks
            total_count: Total number of subtasks

        Returns:
            True if testing should be skipped, False otherwise
        """
        _, skip_testing = get_effective_yolo_mode(
            self.yolo_mode,
            completed_count,
            total_count,
        )
        return skip_testing

    def should_run_code_review(self, completed_count: int) -> bool:
        """Check if a code review should be triggered.

        For YOLO_REVIEW mode, triggers review every YOLO_REVIEW_INTERVAL tasks.
        Tracks triggered reviews to avoid duplicates.

        Args:
            completed_count: Number of completed subtasks

        Returns:
            True if a code review should be triggered now
        """
        if not should_trigger_review(self.yolo_mode, completed_count):
            return False

        # Avoid triggering duplicate reviews for the same count
        if completed_count in self.reviews_triggered:
            return False

        self.reviews_triggered.append(completed_count)
        return True

    def get_status(self, completed_count: int, total_count: int) -> dict[str, Any]:
        """Get comprehensive YOLO mode status.

        Args:
            completed_count: Number of completed subtasks
            total_count: Total number of subtasks

        Returns:
            Dictionary with YOLO mode status information
        """
        return get_yolo_mode_status(
            self.yolo_mode,
            completed_count,
            total_count,
        )


async def run_code_review(
    spec_dir: Path,
    completed_count: int,
) -> dict[str, Any]:
    """Run a code review for YOLO+Review mode.

    This is a placeholder for the actual code review logic which would
    invoke a code review agent or tool.

    Args:
        spec_dir: Path to the spec directory
        completed_count: Number of completed subtasks (for context)

    Returns:
        A dict with code review results:
            - passed: bool indicating if review passed
            - message: Human-readable result message
            - findings: List of review findings (if any)
    """
    # Placeholder implementation - actual code review would be performed here
    # by invoking a code reviewer agent or running static analysis tools
    return {
        "passed": True,
        "message": f"Code review completed at task count {completed_count}",
        "findings": [],
    }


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


def _get_completed_subtasks_from_plan(spec_dir: Path) -> list[dict[str, Any]]:
    """Get list of completed subtasks from the implementation plan.

    Args:
        spec_dir: Path to the spec directory

    Returns:
        List of completed subtask dicts
    """
    plan_path = spec_dir / "implementation_plan.json"
    completed_subtasks: list[dict[str, Any]] = []

    if not plan_path.exists():
        return completed_subtasks

    try:
        with open(plan_path, encoding="utf-8") as f:
            plan = json.load(f)
    except (json.JSONDecodeError, OSError):
        return completed_subtasks

    for phase in plan.get("phases", []):
        for subtask in phase.get("subtasks", []):
            if subtask.get("status") == "completed":
                completed_subtasks.append(subtask)

    return completed_subtasks


async def run_autonomous_agent(
    spec_dir: Path | str,
    *,
    max_subtasks: int | None = None,
    on_subtask_complete: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None,
    on_regression_complete: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    on_code_review_complete: Callable[[dict[str, Any]], Awaitable[None]] | None = None,
    on_testing_skipped: Callable[[str, str], Awaitable[None]] | None = None,
    on_oauth_error: Callable[[OAuthExpiredError, str], Awaitable[None]] | None = None,
    execute_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Run the autonomous coding agent with Focus Mode and YOLO Mode support.

    When Focus Mode is enabled (via task_metadata.json), this function
    executes subtasks one at a time and runs regression tests after
    each completion to ensure no regressions were introduced.

    When YOLO Mode is enabled, testing behavior is modified:
        - YOLO: Skip all browser/integration testing
        - YOLO+Review: Skip testing, trigger code review every 5 tasks
        - YOLO Staged: Skip testing until 75% completion, then full testing

    In normal mode (Focus Mode disabled, YOLO standard), subtasks can be
    executed in parallel or sequentially based on the implementation plan's
    parallelism settings.

    Args:
        spec_dir: Path to the spec directory containing:
            - task_metadata.json (with focusMode and yoloMode settings)
            - implementation_plan.json (with subtasks to execute)
        max_subtasks: Optional maximum number of subtasks to execute
            (useful for testing or partial execution)
        on_subtask_complete: Optional callback called after each subtask
            completes. Receives (subtask_id, result).
        on_regression_complete: Optional callback called after regression
            tests complete. Receives the regression result dict.
        on_code_review_complete: Optional callback called after code review
            completes (YOLO+Review mode). Receives the review result dict.
        on_testing_skipped: Optional callback called when testing is skipped
            due to YOLO mode. Receives (subtask_id, yolo_mode_name).
        on_oauth_error: Optional callback called when OAuth authentication
            expires during execution. Receives (OAuthExpiredError, subtask_id).
            The workflow will be paused after calling this callback.
        execute_fn: Optional custom execution function for testing.
            If not provided, uses the default agent execution logic.

    Returns:
        A dict with the execution summary:
            - completed: List of completed subtask IDs
            - failed: List of failed subtask IDs
            - regression_failures: List of subtask IDs that caused regressions
            - focus_mode: Whether Focus Mode was enabled
            - yolo_mode: The YOLO mode variant that was used
            - testing_skipped_count: Number of subtasks where testing was skipped
            - code_reviews_triggered: Number of code reviews triggered (YOLO+Review)
            - stopped_early: Whether execution stopped early (due to failure/regression)
            - oauth_paused: Whether workflow was paused due to OAuth expiration
            - oauth_error_subtask: Subtask ID where OAuth error occurred (if any)
            - message: Human-readable summary message

    Example:
        >>> # Execute with Focus Mode (reads from task_metadata.json)
        >>> result = await run_autonomous_agent(
        ...     spec_dir=Path(".auto-claude/specs/001-task/")
        ... )
        >>> print(result["message"])
        Focus Mode: 5 subtasks completed, 0 regressions

        >>> # Execute with YOLO Mode callbacks
        >>> async def on_skipped(subtask_id, mode):
        ...     print(f"Skipped testing for {subtask_id} ({mode})")
        >>> result = await run_autonomous_agent(
        ...     spec_dir=Path(".auto-claude/specs/001-task/"),
        ...     on_testing_skipped=on_skipped,
        ... )

    Focus Mode Behavior:
        1. Read focusMode from task_metadata.json
        2. Get the next pending or in_progress subtask
        3. Execute the subtask until it passes
        4. Run regression tests on 3 random previously-passing tasks
        5. If regressions fail, stop and report (fix needed before continuing)
        6. If regressions pass, move to the next subtask
        7. Repeat until all subtasks complete or max_subtasks reached

    YOLO Mode Behavior:
        - YOLO: Skip browser/integration testing for all subtasks
        - YOLO+Review: Skip testing, trigger code review every 5 completed tasks
        - YOLO Staged: Skip testing until 75% of subtasks are completed,
          then enable full testing for remaining subtasks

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

    # Read YOLO Mode setting from task metadata
    yolo_mode_str = get_yolo_mode_from_metadata(spec_dir)
    yolo_mode = YoloMode.from_string(yolo_mode_str)

    # Initialize Focus Mode context
    context = FocusModeContext(
        spec_dir=spec_dir,
        focus_mode_enabled=focus_mode_enabled,
    )

    # Initialize YOLO Mode context
    yolo_context = YoloModeContext(
        spec_dir=spec_dir,
        yolo_mode=yolo_mode,
    )

    # Track execution results
    completed: list[str] = []
    failed: list[str] = []
    regression_failures: list[str] = []
    testing_skipped_count = 0
    code_reviews_triggered = 0
    stopped_early = False
    subtasks_executed = 0
    oauth_paused = False
    oauth_error_subtask: str | None = None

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

        # Execute the subtask with OAuth error handling
        try:
            result = await execute_subtask(subtask, execute_fn=execute_fn)
        except OAuthExpiredError as oauth_error:
            # OAuth token has expired - pause workflow and notify
            oauth_paused = True
            oauth_error_subtask = subtask_id
            stopped_early = True

            # Call the OAuth error callback if provided
            if on_oauth_error is not None:
                await on_oauth_error(oauth_error, subtask_id)

            # Break out of the execution loop - workflow is paused
            break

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

        # Get current task counts for YOLO mode decisions
        completed_count, total_count = context.get_task_counts()
        # Add the just-completed task if not yet reflected in plan
        if subtask_id not in [s.get("id") for s in _get_completed_subtasks_from_plan(spec_dir)]:
            completed_count = len(completed)

        # Determine if testing should be skipped based on YOLO mode
        skip_testing = yolo_context.should_skip_testing(completed_count, total_count)

        if skip_testing:
            # Testing is skipped for this subtask due to YOLO mode
            testing_skipped_count += 1

            # Call the testing skipped callback if provided
            if on_testing_skipped is not None:
                await on_testing_skipped(subtask_id, yolo_mode.value)

        # Check if code review should be triggered (YOLO+Review mode)
        if yolo_context.should_run_code_review(completed_count):
            code_reviews_triggered += 1

            # Run code review
            review_result = await run_code_review(spec_dir, completed_count)

            # Call the code review callback if provided
            if on_code_review_complete is not None:
                await on_code_review_complete(review_result)

        # In Focus Mode, run regression tests after each completion
        # unless YOLO mode is skipping testing
        if focus_mode_enabled and len(completed) > 0 and not skip_testing:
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
    # Determine mode label based on Focus Mode and YOLO Mode
    if focus_mode_enabled:
        mode_label = "Focus Mode"
    elif yolo_mode != YoloMode.STANDARD:
        mode_label = f"YOLO Mode ({yolo_mode.value})"
    else:
        mode_label = "Standard Mode"

    # Handle OAuth paused state first - this takes priority in messaging
    if oauth_paused:
        message = (
            f"⚠️ WORKFLOW PAUSED - OAuth authentication expired\n"
            f"{mode_label}: {len(completed)} subtasks completed before pause.\n"
            f"Paused on subtask: {oauth_error_subtask}\n"
            f"Please run /login to re-authenticate, then resume the workflow."
        )
    # Build the base message
    elif focus_mode_enabled:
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
    elif yolo_mode != YoloMode.STANDARD:
        # YOLO mode message with testing skip info
        if failed:
            message = (
                f"{mode_label}: {len(completed)} completed, {len(failed)} failed, "
                f"{testing_skipped_count} tests skipped"
            )
        else:
            message = (
                f"{mode_label}: {len(completed)} subtasks completed, "
                f"{testing_skipped_count} tests skipped"
            )

        # Add code review info for YOLO+Review mode
        if yolo_mode == YoloMode.YOLO_REVIEW and code_reviews_triggered > 0:
            message += f", {code_reviews_triggered} code reviews"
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
        "yolo_mode": yolo_mode.value,
        "testing_skipped_count": testing_skipped_count,
        "code_reviews_triggered": code_reviews_triggered,
        "stopped_early": stopped_early,
        "oauth_paused": oauth_paused,
        "oauth_error_subtask": oauth_error_subtask,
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


def get_execution_mode_status(spec_dir: Path | str) -> dict[str, Any]:
    """Get comprehensive execution mode status including Focus and YOLO modes.

    This is a synchronous utility function for checking both Focus Mode
    and YOLO Mode status without running the agent.

    Args:
        spec_dir: Path to the spec directory

    Returns:
        A dict with:
            - focus_mode: Focus Mode status dict
            - yolo_mode: YOLO Mode status dict
            - current_subtask: The current in_progress subtask (if any)
            - next_subtask: The next pending subtask (if any)
            - completed_count: Number of completed subtasks
            - pending_count: Number of pending subtasks
            - total_count: Total number of subtasks
    """
    if isinstance(spec_dir, str):
        spec_dir = Path(spec_dir)

    # Get Focus Mode status
    focus_mode_enabled = get_focus_mode_from_metadata(spec_dir)

    # Get YOLO Mode status
    yolo_mode_str = get_yolo_mode_from_metadata(spec_dir)
    yolo_mode = YoloMode.from_string(yolo_mode_str)

    # Initialize context to get subtask info
    context = FocusModeContext(
        spec_dir=spec_dir,
        focus_mode_enabled=focus_mode_enabled,
    )

    current = context.get_current_in_progress_subtask()
    next_pending = context.get_next_pending_subtask()
    completed_count, total_count = context.get_task_counts()

    # Get YOLO mode detailed status
    yolo_status = get_yolo_mode_status(
        yolo_mode,
        completed_count,
        total_count,
    )

    # Calculate pending count
    pending_count = total_count - completed_count
    # Subtract 1 for in_progress task if it exists
    if current is not None:
        pending_count -= 1

    return {
        "focus_mode": {
            "enabled": focus_mode_enabled,
        },
        "yolo_mode": yolo_status,
        "current_subtask": current,
        "next_subtask": next_pending,
        "completed_count": completed_count,
        "pending_count": pending_count,
        "total_count": total_count,
    }
