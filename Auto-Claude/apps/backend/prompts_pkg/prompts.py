"""Prompt utilities for loading and assembling agent prompts.

This module provides functions for reading task metadata and
assembling prompts from various sources (skills, rules, etc.).
"""

from __future__ import annotations

import json
from pathlib import Path

from .rules_loader import get_rules_content_for_prompt
from .skill_loader import SkillContext, get_skill_content_for_prompt, load_skills_for_context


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


def assemble_prompt_with_skills(
    base_prompt: str,
    agent_type: str = "",
    file_paths: list[str] | None = None,
    keywords: list[str] | None = None,
    exclude_contexts: list[str] | None = None,
    backend_dir: Path | None = None,
) -> str:
    """Assemble an agent prompt with rules and contextually matched skills injected.

    This function takes a base prompt and enriches it with:
    1. Rules - always-on coding standards that are unconditionally injected
    2. Skills - contextually matched based on agent type, file patterns, and keywords

    Args:
        base_prompt: The base prompt text to enhance with rules and skills
        agent_type: The type of agent (e.g., 'coder', 'qa', 'architect')
        file_paths: List of file paths being worked on
        keywords: List of keywords extracted from the task context
        exclude_contexts: List of context identifiers to exclude skills from
        backend_dir: Optional explicit backend directory path

    Returns:
        The assembled prompt with rules and skills injected

    Example:
        >>> base = "You are a coding assistant."
        >>> prompt = assemble_prompt_with_skills(
        ...     base_prompt=base,
        ...     agent_type="coder",
        ...     file_paths=["src/components/Button.tsx"],
        ...     keywords=["react", "typescript"]
        ... )
        >>> # prompt now includes rules and relevant React/TypeScript skills
    """
    result = base_prompt

    # Always inject rules first (unconditional)
    rules_content = get_rules_content_for_prompt(backend_dir=backend_dir)
    if rules_content:
        result = f"{result}\n\n{rules_content}"

    # Then inject contextually matched skills
    skill_content = get_skill_content_for_prompt(
        agent_type=agent_type,
        file_paths=file_paths,
        keywords=keywords,
        exclude_contexts=exclude_contexts,
        backend_dir=backend_dir,
    )
    if skill_content:
        result = f"{result}\n\n{skill_content}"

    return result


def assemble_prompt_with_skill_context(
    base_prompt: str,
    context: SkillContext,
    backend_dir: Path | None = None,
) -> str:
    """Assemble an agent prompt with rules and skills using a SkillContext object.

    Convenience wrapper for assemble_prompt_with_skills that accepts
    a SkillContext object instead of individual parameters. Rules are
    always injected unconditionally, while skills are matched based on context.

    Args:
        base_prompt: The base prompt text to enhance with rules and skills
        context: A SkillContext object with all context info
        backend_dir: Optional explicit backend directory path

    Returns:
        The assembled prompt with rules and skills injected

    Example:
        >>> context = SkillContext(
        ...     agent_type="coder",
        ...     file_paths=["src/api/routes.py"],
        ...     keywords=["backend", "api"]
        ... )
        >>> prompt = assemble_prompt_with_skill_context(
        ...     base_prompt="You are a backend developer.",
        ...     context=context
        ... )
    """
    result = base_prompt

    # Always inject rules first (unconditional)
    rules_content = get_rules_content_for_prompt(backend_dir=backend_dir)
    if rules_content:
        result = f"{result}\n\n{rules_content}"

    # Then inject contextually matched skills
    skill_content = get_skill_content_for_prompt(
        context=context,
        backend_dir=backend_dir,
    )
    if skill_content:
        result = f"{result}\n\n{skill_content}"

    return result


def get_matched_skills_for_prompt(
    agent_type: str = "",
    file_paths: list[str] | None = None,
    keywords: list[str] | None = None,
    exclude_contexts: list[str] | None = None,
    backend_dir: Path | None = None,
) -> list[dict]:
    """Get matched skills with metadata for debugging/inspection.

    Returns detailed information about which skills matched and why,
    useful for debugging skill matching rules.

    Args:
        agent_type: The type of agent (e.g., 'coder', 'qa', 'architect')
        file_paths: List of file paths being worked on
        keywords: List of keywords extracted from the task context
        exclude_contexts: List of context identifiers to exclude skills from
        backend_dir: Optional explicit backend directory path

    Returns:
        List of dicts with skill info (id, name, priority, match_reasons)

    Example:
        >>> skills = get_matched_skills_for_prompt(
        ...     agent_type="coder",
        ...     keywords=["testing"]
        ... )
        >>> for skill in skills:
        ...     print(f"{skill['name']}: {skill['match_reasons']}")
    """
    matched = load_skills_for_context(
        agent_type=agent_type,
        file_paths=file_paths,
        keywords=keywords,
        exclude_contexts=exclude_contexts,
        backend_dir=backend_dir,
    )

    return [
        {
            "id": skill.id,
            "name": skill.name,
            "priority": skill.priority,
            "match_reasons": skill.match_reasons,
        }
        for skill in matched
    ]


# Re-export SkillContext and rules functions for convenience
__all__ = [
    "get_focus_mode_from_metadata",
    "get_mode_from_metadata",
    "get_yolo_mode_from_metadata",
    "assemble_prompt_with_skills",
    "assemble_prompt_with_skill_context",
    "get_matched_skills_for_prompt",
    "get_rules_content_for_prompt",
    "SkillContext",
]
