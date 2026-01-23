"""Skill loader for conditional prompt injection.

This module provides functions for loading and matching skills based on
context (agent type, file patterns, keywords) according to skill_rules.json.
"""

from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class SkillContext:
    """Context information used for skill matching.

    Attributes:
        agent_type: The type of agent (e.g., 'coder', 'qa', 'architect')
        file_paths: List of file paths being worked on
        keywords: List of keywords extracted from the task context
        exclude_contexts: List of context identifiers to exclude skills from
    """

    agent_type: str = ""
    file_paths: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    exclude_contexts: list[str] = field(default_factory=list)


@dataclass
class MatchedSkill:
    """A skill that matched the current context.

    Attributes:
        id: Unique identifier for the skill
        name: Human-readable name
        content: The skill markdown content
        priority: Priority for ordering (higher = more important)
        match_reasons: List of reasons why this skill matched
    """

    id: str
    name: str
    content: str
    priority: int
    match_reasons: list[str] = field(default_factory=list)


def _get_skills_dir(backend_dir: Path | None = None) -> Path:
    """Get the skills directory path.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        Path to the skills directory
    """
    if backend_dir is None:
        # Default to relative path from this file
        backend_dir = Path(__file__).parent.parent
    return backend_dir / "skills"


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


def _load_skill_rules(backend_dir: Path | None = None) -> dict[str, Any]:
    """Load skill rules from skill_rules.json.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        The skill rules configuration, or empty dict on error
    """
    config_path = _get_config_dir(backend_dir) / "skill_rules.json"
    if config_path.exists():
        try:
            with open(config_path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def _matches_agent_type(skill_rules: dict[str, Any], agent_type: str) -> bool:
    """Check if the skill matches the given agent type.

    Args:
        skill_rules: The rules dict for a skill
        agent_type: The agent type to match

    Returns:
        True if the agent type matches or no agent types are specified
    """
    agent_types = skill_rules.get("agent_types", [])
    if not agent_types:
        return True  # No restriction means all agents match
    return agent_type.lower() in [at.lower() for at in agent_types]


def _matches_file_patterns(skill_rules: dict[str, Any], file_paths: list[str]) -> list[str]:
    """Check if any file paths match the skill's file patterns.

    Args:
        skill_rules: The rules dict for a skill
        file_paths: List of file paths to check

    Returns:
        List of file paths that matched (empty if none matched)
    """
    patterns = skill_rules.get("file_patterns", [])
    if not patterns:
        return []  # No patterns means no file-based matching

    matched_files = []
    for file_path in file_paths:
        for pattern in patterns:
            # Support both simple glob and path-based patterns
            if fnmatch.fnmatch(file_path, pattern) or fnmatch.fnmatch(
                Path(file_path).name, pattern
            ):
                matched_files.append(file_path)
                break
    return matched_files


def _matches_keywords(
    skill_rules: dict[str, Any],
    keywords: list[str],
    case_sensitive: bool = False,
    partial_match: bool = True,
) -> list[str]:
    """Check if any keywords match the skill's keywords.

    Args:
        skill_rules: The rules dict for a skill
        keywords: List of keywords to check
        case_sensitive: Whether keyword matching is case-sensitive
        partial_match: Whether to allow partial keyword matches

    Returns:
        List of keywords that matched (empty if none matched)
    """
    skill_keywords = skill_rules.get("keywords", [])
    if not skill_keywords:
        return []  # No keywords means no keyword-based matching

    matched_keywords = []
    for keyword in keywords:
        kw = keyword if case_sensitive else keyword.lower()
        for skill_kw in skill_keywords:
            skw = skill_kw if case_sensitive else skill_kw.lower()
            if partial_match:
                # Allow partial matches in either direction
                if kw in skw or skw in kw:
                    matched_keywords.append(keyword)
                    break
            else:
                if kw == skw:
                    matched_keywords.append(keyword)
                    break
    return matched_keywords


def _is_excluded(skill_rules: dict[str, Any], exclude_contexts: list[str]) -> bool:
    """Check if the skill should be excluded based on context.

    Args:
        skill_rules: The rules dict for a skill
        exclude_contexts: List of context identifiers that should exclude this skill

    Returns:
        True if the skill should be excluded
    """
    skill_excludes = skill_rules.get("exclude_contexts", [])
    for ctx in exclude_contexts:
        if ctx in skill_excludes:
            return True
    return False


def _load_skill_content(skill_file: str, backend_dir: Path | None = None) -> str:
    """Load the content of a skill markdown file.

    Args:
        skill_file: The skill filename (e.g., 'coding-standards.md')
        backend_dir: Optional explicit backend directory path

    Returns:
        The skill content, or empty string on error
    """
    skills_dir = _get_skills_dir(backend_dir)
    skill_path = skills_dir / skill_file
    if skill_path.exists():
        try:
            with open(skill_path, encoding="utf-8") as f:
                return f.read()
        except OSError:
            pass
    return ""


def load_skills_for_context(
    context: SkillContext | None = None,
    agent_type: str = "",
    file_paths: list[str] | None = None,
    keywords: list[str] | None = None,
    exclude_contexts: list[str] | None = None,
    backend_dir: Path | None = None,
) -> list[MatchedSkill]:
    """Load and return skills that match the given context.

    This function loads skills conditionally based on the agent type,
    file patterns being worked on, and keywords extracted from the task.
    Skills are prioritized and limited based on global settings.

    Args:
        context: A SkillContext object with all context info (preferred)
        agent_type: The type of agent (e.g., 'coder', 'qa', 'architect')
        file_paths: List of file paths being worked on
        keywords: List of keywords extracted from the task context
        exclude_contexts: List of context identifiers to exclude skills from
        backend_dir: Optional explicit backend directory path

    Returns:
        List of MatchedSkill objects sorted by priority (highest first)

    Example:
        >>> context = SkillContext(
        ...     agent_type="coder",
        ...     file_paths=["src/components/Button.tsx"],
        ...     keywords=["react", "component"]
        ... )
        >>> skills = load_skills_for_context(context)
        >>> for skill in skills:
        ...     print(f"Matched: {skill.name}")
    """
    # Handle both SkillContext object and individual parameters
    if context is not None:
        agent_type = context.agent_type
        file_paths = context.file_paths
        keywords = context.keywords
        exclude_contexts = context.exclude_contexts

    # Default empty lists
    file_paths = file_paths or []
    keywords = keywords or []
    exclude_contexts = exclude_contexts or []

    # Load rules configuration
    rules_config = _load_skill_rules(backend_dir)
    if not rules_config:
        return []

    # Get global settings
    global_settings = rules_config.get("global_settings", {})
    max_skills = global_settings.get("max_skills_per_context", 5)
    case_sensitive = global_settings.get("case_sensitive_keywords", False)
    partial_match = global_settings.get("match_partial_keywords", True)

    # Get skills list
    skills = rules_config.get("skills", [])
    matched_skills: list[MatchedSkill] = []

    for skill in skills:
        # Skip disabled skills
        if not skill.get("enabled", True):
            continue

        skill_rules = skill.get("rules", {})
        match_type = skill_rules.get("match_type", "any")

        # Check exclusions first
        if _is_excluded(skill_rules, exclude_contexts):
            continue

        # Collect match reasons
        match_reasons: list[str] = []
        matches: dict[str, bool] = {
            "agent_type": False,
            "file_patterns": False,
            "keywords": False,
        }

        # Check agent type match
        if agent_type and _matches_agent_type(skill_rules, agent_type):
            matches["agent_type"] = True
            match_reasons.append(f"agent_type: {agent_type}")

        # Check file pattern matches
        matched_files = _matches_file_patterns(skill_rules, file_paths)
        if matched_files:
            matches["file_patterns"] = True
            match_reasons.append(f"file_patterns: {', '.join(matched_files[:3])}")

        # Check keyword matches
        matched_kws = _matches_keywords(skill_rules, keywords, case_sensitive, partial_match)
        if matched_kws:
            matches["keywords"] = True
            match_reasons.append(f"keywords: {', '.join(matched_kws[:3])}")

        # Determine if skill matches based on match_type
        has_match = False
        if match_type == "any":
            # Any rule matching is sufficient
            has_match = any(matches.values())
        elif match_type == "all":
            # All non-empty rule sets must match
            # Only check rules that have values defined
            if skill_rules.get("agent_types") and not matches["agent_type"]:
                has_match = False
            elif skill_rules.get("file_patterns") and not matches["file_patterns"]:
                has_match = False
            elif skill_rules.get("keywords") and not matches["keywords"]:
                has_match = False
            else:
                has_match = any(matches.values())

        if has_match:
            # Load skill content
            content = _load_skill_content(skill.get("file", ""), backend_dir)
            if content:
                matched_skills.append(
                    MatchedSkill(
                        id=skill.get("id", ""),
                        name=skill.get("name", ""),
                        content=content,
                        priority=skill.get("priority", 0),
                        match_reasons=match_reasons,
                    )
                )

    # Sort by priority (highest first) and limit
    matched_skills.sort(key=lambda s: s.priority, reverse=True)
    return matched_skills[:max_skills]


def get_skill_content_for_prompt(
    context: SkillContext | None = None,
    agent_type: str = "",
    file_paths: list[str] | None = None,
    keywords: list[str] | None = None,
    exclude_contexts: list[str] | None = None,
    backend_dir: Path | None = None,
) -> str:
    """Load skills and format them for prompt injection.

    Convenience function that loads matching skills and concatenates
    their content with appropriate headers.

    Args:
        context: A SkillContext object with all context info (preferred)
        agent_type: The type of agent (e.g., 'coder', 'qa', 'architect')
        file_paths: List of file paths being worked on
        keywords: List of keywords extracted from the task context
        exclude_contexts: List of context identifiers to exclude skills from
        backend_dir: Optional explicit backend directory path

    Returns:
        Formatted string with all matching skill content, or empty string

    Example:
        >>> content = get_skill_content_for_prompt(
        ...     agent_type="coder",
        ...     file_paths=["src/api/routes.py"],
        ...     keywords=["backend", "api"]
        ... )
        >>> if content:
        ...     prompt = f"{base_prompt}\\n\\n{content}"
    """
    skills = load_skills_for_context(
        context=context,
        agent_type=agent_type,
        file_paths=file_paths,
        keywords=keywords,
        exclude_contexts=exclude_contexts,
        backend_dir=backend_dir,
    )

    if not skills:
        return ""

    parts = ["## Contextual Skills\n"]
    for skill in skills:
        parts.append(f"### {skill.name}\n\n{skill.content}\n")

    return "\n".join(parts)


def list_available_skills(backend_dir: Path | None = None) -> list[dict[str, Any]]:
    """List all available skills with their metadata.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        List of skill metadata dicts (id, name, description, enabled, priority)
    """
    rules_config = _load_skill_rules(backend_dir)
    if not rules_config:
        return []

    result = []
    for skill in rules_config.get("skills", []):
        result.append(
            {
                "id": skill.get("id", ""),
                "name": skill.get("name", ""),
                "description": skill.get("description", ""),
                "enabled": skill.get("enabled", True),
                "priority": skill.get("priority", 0),
                "file": skill.get("file", ""),
            }
        )
    return result
