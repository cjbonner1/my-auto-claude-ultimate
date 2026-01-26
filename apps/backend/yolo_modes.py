"""YOLO Mode configuration and utilities.

YOLO Mode enables rapid prototyping by modifying testing behavior:
- Standard: Full testing (default behavior)
- YOLO: Skip all browser/integration testing
- YOLO+Review: Skip testing but add periodic code reviews every 5 tasks
- YOLO Staged: Skip testing until 75% completion, then enable full testing

This module provides the YoloMode enum and utilities for determining
the effective YOLO mode based on task metadata and progress.
"""

from __future__ import annotations

from enum import Enum
from typing import Literal

# Type alias for YOLO mode string values (matches frontend TypeScript type)
YoloModeValue = Literal["standard", "yolo", "yolo_review", "yolo_staged"]


class YoloMode(Enum):
    """YOLO Mode variants for controlling testing behavior.

    Attributes:
        STANDARD: Full testing enabled (default, backward-compatible)
        YOLO: Skip all browser/integration testing for rapid iteration
        YOLO_REVIEW: Skip testing but trigger code review every 5 tasks
        YOLO_STAGED: Skip testing until 75% completion, then full testing
    """

    STANDARD = "standard"
    YOLO = "yolo"
    YOLO_REVIEW = "yolo_review"
    YOLO_STAGED = "yolo_staged"

    @classmethod
    def from_string(cls, value: str | None) -> "YoloMode":
        """Convert a string value to YoloMode enum.

        Args:
            value: String representation of the YOLO mode

        Returns:
            The corresponding YoloMode enum value, defaults to STANDARD
        """
        if value is None:
            return cls.STANDARD

        try:
            return cls(value.lower())
        except ValueError:
            return cls.STANDARD

    @property
    def skip_testing(self) -> bool:
        """Check if this mode skips testing.

        Returns:
            True if testing should be skipped (YOLO or YOLO_REVIEW modes)
        """
        return self in (YoloMode.YOLO, YoloMode.YOLO_REVIEW)

    @property
    def requires_review(self) -> bool:
        """Check if this mode requires periodic code reviews.

        Returns:
            True if periodic code reviews are required (YOLO_REVIEW mode)
        """
        return self == YoloMode.YOLO_REVIEW

    @property
    def is_staged(self) -> bool:
        """Check if this mode uses staged testing (75% threshold).

        Returns:
            True if this is YOLO_STAGED mode
        """
        return self == YoloMode.YOLO_STAGED


# Constants for YOLO mode behavior
YOLO_REVIEW_INTERVAL = 5  # Trigger code review every N tasks
YOLO_STAGED_THRESHOLD = 0.75  # Enable testing at 75% completion


def get_effective_yolo_mode(
    yolo_mode: YoloMode,
    completed_tasks: int = 0,
    total_tasks: int = 0,
) -> tuple[YoloMode, bool]:
    """Calculate the effective YOLO mode based on progress.

    For YOLO_STAGED mode, this function determines whether testing
    should be enabled based on the completion percentage.

    Args:
        yolo_mode: The configured YOLO mode from task_metadata.json
        completed_tasks: Number of completed subtasks
        total_tasks: Total number of subtasks in the implementation plan

    Returns:
        A tuple of (effective_mode, should_skip_testing) where:
        - effective_mode: The YOLO mode to apply (may differ from input for staged)
        - should_skip_testing: Whether to skip browser/integration testing

    Example:
        >>> mode = YoloMode.YOLO_STAGED
        >>> effective, skip = get_effective_yolo_mode(mode, 8, 10)
        >>> # At 80% completion, YOLO_STAGED switches to STANDARD
        >>> print(effective, skip)
        YoloMode.STANDARD False
    """
    # Standard mode always runs full testing
    if yolo_mode == YoloMode.STANDARD:
        return yolo_mode, False

    # Pure YOLO mode always skips testing
    if yolo_mode == YoloMode.YOLO:
        return yolo_mode, True

    # YOLO+Review skips testing but requires periodic reviews
    if yolo_mode == YoloMode.YOLO_REVIEW:
        return yolo_mode, True

    # YOLO Staged: Skip testing until reaching the threshold
    if yolo_mode == YoloMode.YOLO_STAGED:
        if total_tasks == 0:
            # No tasks defined yet, default to skipping
            return yolo_mode, True

        completion_ratio = completed_tasks / total_tasks
        if completion_ratio >= YOLO_STAGED_THRESHOLD:
            # Past threshold, enable full testing (effective mode becomes STANDARD)
            return YoloMode.STANDARD, False
        else:
            # Below threshold, skip testing
            return yolo_mode, True

    # Fallback to standard behavior
    return YoloMode.STANDARD, False


def should_trigger_review(
    yolo_mode: YoloMode,
    completed_tasks: int,
) -> bool:
    """Check if a code review should be triggered based on task count.

    For YOLO_REVIEW mode, this triggers a code review every N tasks
    (defined by YOLO_REVIEW_INTERVAL).

    Args:
        yolo_mode: The current YOLO mode
        completed_tasks: Number of completed subtasks

    Returns:
        True if a code review should be triggered

    Example:
        >>> should_trigger_review(YoloMode.YOLO_REVIEW, 5)
        True
        >>> should_trigger_review(YoloMode.YOLO_REVIEW, 7)
        False
        >>> should_trigger_review(YoloMode.YOLO, 5)
        False
    """
    if not yolo_mode.requires_review:
        return False

    if completed_tasks == 0:
        return False

    return completed_tasks % YOLO_REVIEW_INTERVAL == 0


def get_yolo_mode_description(mode: YoloMode) -> str:
    """Get a human-readable description of a YOLO mode.

    Args:
        mode: The YOLO mode to describe

    Returns:
        A description string for display to users
    """
    descriptions = {
        YoloMode.STANDARD: "Full testing enabled - all browser and integration tests run",
        YoloMode.YOLO: "Rapid mode - skip all testing for maximum speed",
        YoloMode.YOLO_REVIEW: "Rapid mode with reviews - skip testing, code review every 5 tasks",
        YoloMode.YOLO_STAGED: "Staged mode - skip testing until 75% complete, then full testing",
    }
    return descriptions.get(mode, "Unknown mode")


def calculate_completion_percentage(
    completed_tasks: int,
    total_tasks: int,
) -> float:
    """Calculate task completion percentage.

    Args:
        completed_tasks: Number of completed subtasks
        total_tasks: Total number of subtasks

    Returns:
        Completion percentage as a float (0.0 to 1.0)
    """
    if total_tasks == 0:
        return 0.0
    return min(completed_tasks / total_tasks, 1.0)


def get_yolo_mode_status(
    yolo_mode: YoloMode,
    completed_tasks: int = 0,
    total_tasks: int = 0,
) -> dict:
    """Get comprehensive status information about YOLO mode.

    Provides all relevant information about the current YOLO mode state,
    including effective mode, testing status, and review triggers.

    Args:
        yolo_mode: The configured YOLO mode
        completed_tasks: Number of completed subtasks
        total_tasks: Total number of subtasks

    Returns:
        Dictionary containing mode status information

    Example:
        >>> status = get_yolo_mode_status(YoloMode.YOLO_STAGED, 7, 10)
        >>> print(status)
        {
            'configured_mode': 'yolo_staged',
            'effective_mode': 'yolo_staged',
            'skip_testing': True,
            'completion_percentage': 0.7,
            'threshold_reached': False,
            'review_due': False,
            'description': 'Staged mode - skip testing until 75% complete...'
        }
    """
    effective_mode, skip_testing = get_effective_yolo_mode(
        yolo_mode, completed_tasks, total_tasks
    )
    completion = calculate_completion_percentage(completed_tasks, total_tasks)
    review_due = should_trigger_review(yolo_mode, completed_tasks)

    return {
        "configured_mode": yolo_mode.value,
        "effective_mode": effective_mode.value,
        "skip_testing": skip_testing,
        "completion_percentage": completion,
        "threshold_reached": completion >= YOLO_STAGED_THRESHOLD,
        "review_due": review_due,
        "description": get_yolo_mode_description(yolo_mode),
    }
