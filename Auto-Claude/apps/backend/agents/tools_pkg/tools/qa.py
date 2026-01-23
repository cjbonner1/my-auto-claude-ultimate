"""QA tools for Auto-Claude agents.

This module provides quality assurance tools including regression testing
support for Focus Mode execution.
"""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any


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
