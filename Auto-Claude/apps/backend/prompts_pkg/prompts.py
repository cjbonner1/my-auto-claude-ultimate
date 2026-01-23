"""Prompt utilities for loading and assembling agent prompts.

This module provides functions for reading task metadata and
assembling prompts from various sources (skills, rules, etc.).
"""

from __future__ import annotations

import json
from pathlib import Path


def get_focus_mode_from_metadata(spec_dir: Path) -> bool:
    """Read focusMode setting from task_metadata.json.

    Focus Mode enables sequential single-task execution where the agent
    works on ONE subtask until it passes, then runs regression tests
    on previously-passing tasks before moving to the next subtask.

    Args:
        spec_dir: Path to the spec directory containing task_metadata.json

    Returns:
        True if Focus Mode is enabled, False otherwise (default)

    Example:
        >>> spec_dir = Path(".auto-claude/specs/001-task/")
        >>> is_focus_mode = get_focus_mode_from_metadata(spec_dir)
        >>> if is_focus_mode:
        ...     # Run single-task execution with regression testing
        ...     pass
    """
    metadata_path = spec_dir / "task_metadata.json"
    if metadata_path.exists():
        try:
            with open(metadata_path, encoding="utf-8") as f:
                metadata = json.load(f)
                # Return the focusMode value, defaulting to False for backward compatibility
                return metadata.get("focusMode", False)
        except (json.JSONDecodeError, OSError):
            # Handle corrupted or unreadable files gracefully
            pass
    return False


def get_mode_from_metadata(spec_dir: Path) -> str | None:
    """Read mode setting from task_metadata.json.

    Args:
        spec_dir: Path to the spec directory containing task_metadata.json

    Returns:
        The mode name string if set, None otherwise
    """
    metadata_path = spec_dir / "task_metadata.json"
    if metadata_path.exists():
        try:
            with open(metadata_path, encoding="utf-8") as f:
                metadata = json.load(f)
                return metadata.get("modeName")
        except (json.JSONDecodeError, OSError):
            pass
    return None


def get_yolo_mode_from_metadata(spec_dir: Path) -> bool:
    """Read yoloMode setting from task_metadata.json.

    YOLO Mode enables automatic permission granting where the agent
    can execute commands without explicit user confirmation for each action.

    Args:
        spec_dir: Path to the spec directory containing task_metadata.json

    Returns:
        True if YOLO Mode is enabled, False otherwise (default)

    Example:
        >>> spec_dir = Path(".auto-claude/specs/001-task/")
        >>> is_yolo_mode = get_yolo_mode_from_metadata(spec_dir)
        >>> if is_yolo_mode:
        ...     # Grant permissions automatically
        ...     pass
    """
    metadata_path = spec_dir / "task_metadata.json"
    if metadata_path.exists():
        try:
            with open(metadata_path, encoding="utf-8") as f:
                metadata = json.load(f)
                # Return the yoloMode value, defaulting to False for backward compatibility
                return metadata.get("yoloMode", False)
        except (json.JSONDecodeError, OSError):
            # Handle corrupted or unreadable files gracefully
            pass
    return False
