"""Rules loader for always-on prompt injection.

This module provides functions for loading all rules from the rules/
directory. Unlike skills which are conditionally injected based on
context, rules are ALWAYS injected into all agent prompts.
"""

from __future__ import annotations

from pathlib import Path


def _get_rules_dir(backend_dir: Path | None = None) -> Path:
    """Get the rules directory path.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        Path to the rules directory
    """
    if backend_dir is None:
        # Default to relative path from this file
        backend_dir = Path(__file__).parent.parent
    return backend_dir / "rules"


def _load_rule_file(rule_path: Path) -> tuple[str, str]:
    """Load a single rule markdown file.

    Args:
        rule_path: Path to the rule markdown file

    Returns:
        Tuple of (rule_name, content) where rule_name is derived from
        the filename (e.g., 'coding-style.md' -> 'Coding Style')
    """
    try:
        with open(rule_path, encoding="utf-8") as f:
            content = f.read()
        # Convert filename to title (e.g., 'coding-style.md' -> 'Coding Style')
        rule_name = rule_path.stem.replace("-", " ").replace("_", " ").title()
        return rule_name, content
    except OSError:
        return "", ""


def load_all_rules(backend_dir: Path | None = None) -> list[dict[str, str]]:
    """Load all rules from the rules directory.

    Rules are always-on coding standards that are unconditionally
    injected into all agent prompts. Each rule file in the rules/
    directory is loaded and returned.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        List of dicts with 'name' and 'content' keys for each rule,
        sorted alphabetically by name

    Example:
        >>> rules = load_all_rules()
        >>> for rule in rules:
        ...     print(f"Rule: {rule['name']}")
        Rule: Coding Style
        Rule: Git Workflow
        Rule: Security
        Rule: Testing
    """
    rules_dir = _get_rules_dir(backend_dir)

    if not rules_dir.exists():
        return []

    rules: list[dict[str, str]] = []

    # Load all markdown files from the rules directory
    try:
        for rule_path in sorted(rules_dir.glob("*.md")):
            name, content = _load_rule_file(rule_path)
            if name and content:
                rules.append({
                    "name": name,
                    "content": content,
                    "file": rule_path.name,
                })
    except OSError:
        # Handle any filesystem errors gracefully
        pass

    return rules


def get_rules_content_for_prompt(backend_dir: Path | None = None) -> str:
    """Load all rules and format them for prompt injection.

    Convenience function that loads all rules and concatenates
    their content with appropriate headers. This content should
    be appended to all agent prompts.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        Formatted string with all rule content, or empty string
        if no rules are found

    Example:
        >>> content = get_rules_content_for_prompt()
        >>> if content:
        ...     prompt = f"{base_prompt}\\n\\n{content}"
    """
    rules = load_all_rules(backend_dir)

    if not rules:
        return ""

    parts = ["## Coding Rules\n"]
    parts.append("The following rules must ALWAYS be followed:\n")

    for rule in rules:
        parts.append(f"### {rule['name']}\n\n{rule['content']}\n")

    return "\n".join(parts)


def list_available_rules(backend_dir: Path | None = None) -> list[dict[str, str]]:
    """List all available rules with their metadata.

    Args:
        backend_dir: Optional explicit backend directory path

    Returns:
        List of rule metadata dicts (name, file, content_preview)
    """
    rules = load_all_rules(backend_dir)

    result = []
    for rule in rules:
        # Create a preview of the first 100 characters
        content_preview = rule.get("content", "")[:100]
        if len(rule.get("content", "")) > 100:
            content_preview += "..."

        result.append({
            "name": rule.get("name", ""),
            "file": rule.get("file", ""),
            "content_preview": content_preview,
        })

    return result


# Public API
__all__ = [
    "load_all_rules",
    "get_rules_content_for_prompt",
    "list_available_rules",
]
