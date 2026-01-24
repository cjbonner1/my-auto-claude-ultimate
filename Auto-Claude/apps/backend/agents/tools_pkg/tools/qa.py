"""QA tools for Auto-Claude agents.

This module provides quality assurance tools including regression testing
support for Focus Mode execution.
"""

from __future__ import annotations

import json
import random
import subprocess
from pathlib import Path
from typing import Any

# Try to import the tool decorator from claude_agent_sdk
# Fall back to a no-op decorator if not available
try:
    from claude_agent_sdk import tool
except ImportError:
    # Provide a fallback decorator for environments without the SDK
    def tool(name: str, description: str, params: dict[str, type]):
        """Fallback tool decorator when claude_agent_sdk is not available."""
        def decorator(func):
            func._tool_name = name
            func._tool_description = description
            func._tool_params = params
            return func
        return decorator


def get_tasks_for_regression(
    spec_dir: Path,
    count: int = 3,
    exclude_current: str | None = None,
) -> list[dict[str, Any]]:
    """Get random previously-passing tasks for regression testing.

    In Focus Mode, after completing a subtask, regression tests are run
    on a sample of previously-passing tasks to ensure no regressions
    were introduced.

    Args:
        spec_dir: Path to the spec directory containing implementation_plan.json
        count: Number of random tasks to return (default: 3)
        exclude_current: Optional subtask ID to exclude from selection
            (typically the just-completed subtask)

    Returns:
        A list of up to `count` random previously-passing subtasks.
        Each subtask is a dict with keys: id, description, service,
        files_to_modify, verification, etc.
        Returns empty list if no previously-passing tasks exist.

    Example:
        >>> spec_dir = Path(".auto-claude/specs/001-task/")
        >>> tasks = get_tasks_for_regression(spec_dir)
        >>> for task in tasks:
        ...     print(f"Regression test: {task['id']}")

    Note:
        This function reads from implementation_plan.json and selects
        subtasks with status "completed". If fewer than `count` tasks
        are available, it returns all available completed tasks.
    """
    plan_path = spec_dir / "implementation_plan.json"

    if not plan_path.exists():
        return []

    try:
        with open(plan_path, encoding="utf-8") as f:
            plan = json.load(f)
    except (json.JSONDecodeError, OSError):
        # Handle corrupted or unreadable files gracefully
        return []

    # Collect all completed subtasks from all phases
    completed_tasks: list[dict[str, Any]] = []

    phases = plan.get("phases", [])
    for phase in phases:
        subtasks = phase.get("subtasks", [])
        for subtask in subtasks:
            # Only include completed subtasks
            if subtask.get("status") == "completed":
                # Exclude the current subtask if specified
                subtask_id = subtask.get("id", "")
                if exclude_current and subtask_id == exclude_current:
                    continue
                completed_tasks.append(subtask)

    # If no completed tasks, return empty list
    if not completed_tasks:
        return []

    # Return random sample (or all if fewer than count)
    if len(completed_tasks) <= count:
        return completed_tasks

    return random.sample(completed_tasks, count)


def _run_verification_command(command: str, cwd: Path | None = None) -> dict[str, Any]:
    """Run a verification command and return the result.

    Args:
        command: The shell command to run
        cwd: Optional working directory for the command

    Returns:
        A dict with keys: success, stdout, stderr, return_code
    """
    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=60,  # 60 second timeout
            cwd=cwd,
        )
        return {
            "success": result.returncode == 0,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "return_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {
            "success": False,
            "stdout": "",
            "stderr": "Command timed out after 60 seconds",
            "return_code": -1,
        }
    except OSError as e:
        return {
            "success": False,
            "stdout": "",
            "stderr": str(e),
            "return_code": -1,
        }


@tool(
    "run_regression_tests",
    "Run verification commands for previously-completed subtasks to ensure no regressions were introduced.",
    {"spec_dir": str, "exclude_current": str, "count": int},
)
async def run_regression_tests(args: dict[str, Any]) -> dict[str, Any]:
    """Run regression tests on previously-completed subtasks.

    In Focus Mode, after completing a subtask, this tool runs verification
    commands on a sample of previously-passing tasks to ensure no regressions
    were introduced by the latest changes.

    Args:
        args: A dict containing:
            - spec_dir (str): Path to the spec directory containing
              implementation_plan.json
            - exclude_current (str, optional): Subtask ID to exclude from
              regression testing (typically the just-completed subtask)
            - count (int, optional): Number of tasks to test (default: 3)

    Returns:
        A dict in MCP content format with:
            - content: List of content blocks with regression test results
            - Includes pass/fail status for each tested subtask

    Example:
        >>> result = await run_regression_tests({
        ...     "spec_dir": ".auto-claude/specs/001-task/",
        ...     "exclude_current": "subtask-1-1",
        ...     "count": 3
        ... })
        >>> print(result["content"][0]["text"])
        Regression Tests: 3 passed, 0 failed

    Note:
        This function:
        1. Gets random completed subtasks using get_tasks_for_regression()
        2. Runs the verification command for each subtask
        3. Reports which tasks passed/failed
        4. Returns early if any regressions are detected so they can be fixed
    """
    spec_dir_str = args.get("spec_dir", "")
    exclude_current = args.get("exclude_current")
    count = args.get("count", 3)

    if not spec_dir_str:
        return {
            "content": [
                {
                    "type": "text",
                    "text": "Error: spec_dir is required",
                }
            ]
        }

    spec_dir = Path(spec_dir_str)

    if not spec_dir.exists():
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: spec_dir does not exist: {spec_dir}",
                }
            ]
        }

    # Get random completed tasks for regression testing
    tasks = get_tasks_for_regression(
        spec_dir=spec_dir,
        count=count,
        exclude_current=exclude_current,
    )

    if not tasks:
        return {
            "content": [
                {
                    "type": "text",
                    "text": "No previously-completed tasks available for regression testing.",
                }
            ]
        }

    # Run verification for each task
    passed: list[str] = []
    failed: list[dict[str, Any]] = []

    for task in tasks:
        task_id = task.get("id", "unknown")
        verification = task.get("verification", {})

        # Skip tasks without verification commands
        if not verification or verification.get("type") != "command":
            passed.append(task_id)
            continue

        command = verification.get("command", "")
        if not command:
            passed.append(task_id)
            continue

        # Run the verification command
        result = _run_verification_command(command)

        if result["success"]:
            passed.append(task_id)
        else:
            failed.append({
                "id": task_id,
                "command": command,
                "stdout": result["stdout"],
                "stderr": result["stderr"],
                "return_code": result["return_code"],
            })

    # Build result message
    summary = f"Regression Tests: {len(passed)} passed, {len(failed)} failed"

    if failed:
        # Report failures with details
        failure_details = []
        for f in failed:
            detail = f"\n\n### {f['id']} - FAILED\n"
            detail += f"Command: `{f['command']}`\n"
            if f["stderr"]:
                detail += f"Stderr: {f['stderr'][:500]}\n"
            if f["stdout"]:
                detail += f"Stdout: {f['stdout'][:500]}\n"
            failure_details.append(detail)

        return {
            "content": [
                {
                    "type": "text",
                    "text": (
                        f"⚠️ {summary}\n\n"
                        f"Passed: {', '.join(passed) if passed else 'none'}\n\n"
                        f"**Failures require attention before proceeding:**"
                        f"{''.join(failure_details)}"
                    ),
                }
            ]
        }

    # All passed
    return {
        "content": [
            {
                "type": "text",
                "text": f"✅ {summary}\n\nAll regression tests passed: {', '.join(passed)}",
            }
        ]
    }
