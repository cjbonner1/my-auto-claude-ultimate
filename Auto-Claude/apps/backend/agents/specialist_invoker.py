"""Specialist Agent Invoker for Auto-Claude.

This module provides functionality for main agents to invoke specialist agents
on-demand for expert assistance. Specialist agents include:
- Architect: High-level technical decisions and system design
- Code Reviewer: Code quality, best practices, and style review
- Security Reviewer: Security vulnerability analysis and recommendations

Specialist agents are invoked with specific context and return structured
responses that can be used by the main agent to inform its decisions.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Awaitable


class SpecialistType(Enum):
    """Available specialist agent types."""

    ARCHITECT = "architect"
    CODE_REVIEWER = "code-reviewer"
    SECURITY_REVIEWER = "security-reviewer"

    @classmethod
    def from_string(cls, value: str) -> SpecialistType:
        """Convert a string to SpecialistType enum.

        Args:
            value: String value (e.g., 'architect', 'code-reviewer')

        Returns:
            Corresponding SpecialistType enum value.

        Raises:
            ValueError: If the string doesn't match any specialist type.
        """
        value_lower = value.lower().replace("_", "-")
        for specialist in cls:
            if specialist.value == value_lower:
                return specialist
        raise ValueError(
            f"Unknown specialist type: {value}. "
            f"Available types: {[s.value for s in cls]}"
        )

    @property
    def display_name(self) -> str:
        """Get human-readable display name for the specialist."""
        names = {
            SpecialistType.ARCHITECT: "Architect",
            SpecialistType.CODE_REVIEWER: "Code Reviewer",
            SpecialistType.SECURITY_REVIEWER: "Security Reviewer",
        }
        return names.get(self, self.value.replace("-", " ").title())


@dataclass
class SpecialistContext:
    """Context provided to a specialist agent for analysis.

    Attributes:
        specialist_type: The type of specialist to invoke.
        request: The specific request or question for the specialist.
        files: List of file paths relevant to the request.
        code_snippets: Code snippets to analyze (if not reading full files).
        additional_context: Any additional context or constraints.
        spec_dir: Path to the spec directory for accessing task metadata.
    """

    specialist_type: SpecialistType
    request: str
    files: list[str] = field(default_factory=list)
    code_snippets: dict[str, str] = field(default_factory=dict)
    additional_context: str = ""
    spec_dir: Path | None = None


@dataclass
class SpecialistResult:
    """Result from a specialist agent invocation.

    Attributes:
        specialist_type: The type of specialist that was invoked.
        success: Whether the invocation completed successfully.
        response: The specialist's response/analysis.
        recommendations: List of specific recommendations from the specialist.
        findings: List of findings or issues identified.
        metadata: Additional metadata about the invocation.
    """

    specialist_type: SpecialistType
    success: bool
    response: str
    recommendations: list[str] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def _get_prompts_dir() -> Path:
    """Get the path to the specialist agent prompts directory.

    Returns:
        Path to the prompts directory.
    """
    # The prompts directory is relative to this file
    return Path(__file__).parent / "prompts"


def _load_specialist_prompt(specialist_type: SpecialistType) -> str | None:
    """Load the prompt for a specialist agent.

    Args:
        specialist_type: The type of specialist to load the prompt for.

    Returns:
        The prompt content as a string, or None if not found.
    """
    prompts_dir = _get_prompts_dir()
    prompt_file = prompts_dir / f"{specialist_type.value}.md"

    if not prompt_file.exists():
        return None

    try:
        with open(prompt_file, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def list_available_specialists() -> list[dict[str, Any]]:
    """List all available specialist agents with their metadata.

    Returns:
        List of dicts containing specialist information:
            - type: The specialist type value
            - display_name: Human-readable name
            - prompt_available: Whether the prompt file exists
            - description: Brief description of the specialist's role
    """
    descriptions = {
        SpecialistType.ARCHITECT: (
            "High-level technical decisions, system design, "
            "architecture patterns, and technology choices"
        ),
        SpecialistType.CODE_REVIEWER: (
            "Code quality review, best practices, style consistency, "
            "and maintainability assessment"
        ),
        SpecialistType.SECURITY_REVIEWER: (
            "Security vulnerability analysis, threat assessment, "
            "and security best practices"
        ),
    }

    specialists = []
    for specialist_type in SpecialistType:
        prompt = _load_specialist_prompt(specialist_type)
        specialists.append({
            "type": specialist_type.value,
            "display_name": specialist_type.display_name,
            "prompt_available": prompt is not None,
            "description": descriptions.get(specialist_type, ""),
        })

    return specialists


def get_specialist_prompt(specialist_type: SpecialistType | str) -> str | None:
    """Get the prompt content for a specialist agent.

    Args:
        specialist_type: The specialist type (enum or string).

    Returns:
        The prompt content, or None if not found.
    """
    if isinstance(specialist_type, str):
        specialist_type = SpecialistType.from_string(specialist_type)

    return _load_specialist_prompt(specialist_type)


def _build_specialist_input(
    context: SpecialistContext,
    prompt: str,
) -> str:
    """Build the full input for a specialist agent invocation.

    Args:
        context: The specialist context with request details.
        prompt: The specialist's base prompt.

    Returns:
        The complete input string for the specialist.
    """
    parts = [prompt, "\n\n---\n\n# Request\n\n", context.request]

    # Add file context if provided
    if context.files:
        parts.append("\n\n## Relevant Files\n\n")
        for file_path in context.files:
            parts.append(f"- `{file_path}`\n")

    # Add code snippets if provided
    if context.code_snippets:
        parts.append("\n\n## Code to Analyze\n\n")
        for name, code in context.code_snippets.items():
            parts.append(f"### {name}\n\n```\n{code}\n```\n\n")

    # Add additional context if provided
    if context.additional_context:
        parts.append("\n\n## Additional Context\n\n")
        parts.append(context.additional_context)

    return "".join(parts)


async def invoke_specialist(
    specialist_type: SpecialistType | str,
    request: str,
    *,
    files: list[str] | None = None,
    code_snippets: dict[str, str] | None = None,
    additional_context: str = "",
    spec_dir: Path | str | None = None,
    execute_fn: Callable[[str, str], Awaitable[str]] | None = None,
) -> SpecialistResult:
    """Invoke a specialist agent for expert assistance.

    This function allows main agents (like the coder) to request help from
    specialist agents for specific tasks like architecture review, code
    review, or security analysis.

    Args:
        specialist_type: The type of specialist to invoke (enum or string).
        request: The specific request or question for the specialist.
        files: Optional list of file paths relevant to the request.
        code_snippets: Optional dict of code snippets to analyze
            (key: name, value: code).
        additional_context: Optional additional context or constraints.
        spec_dir: Optional path to the spec directory for task context.
        execute_fn: Optional custom execution function for testing.
            Signature: async (prompt: str, input: str) -> str
            If not provided, returns a placeholder response.

    Returns:
        SpecialistResult with the specialist's response and recommendations.

    Example:
        >>> # Request architecture review
        >>> result = await invoke_specialist(
        ...     "architect",
        ...     "Review the proposed database schema for the user authentication system",
        ...     files=["models/user.py", "migrations/001_create_users.sql"],
        ...     additional_context="Using PostgreSQL with SQLAlchemy ORM",
        ... )
        >>> print(result.response)

        >>> # Request security review
        >>> result = await invoke_specialist(
        ...     SpecialistType.SECURITY_REVIEWER,
        ...     "Analyze the authentication flow for vulnerabilities",
        ...     code_snippets={
        ...         "auth.py": "def authenticate(user, password): ...",
        ...     },
        ... )
        >>> for rec in result.recommendations:
        ...     print(f"- {rec}")

    Raises:
        ValueError: If the specialist type is unknown or prompt not found.
    """
    # Convert string to enum if needed
    if isinstance(specialist_type, str):
        specialist_type = SpecialistType.from_string(specialist_type)

    # Normalize spec_dir
    if isinstance(spec_dir, str):
        spec_dir = Path(spec_dir)

    # Load the specialist prompt
    prompt = _load_specialist_prompt(specialist_type)
    if prompt is None:
        return SpecialistResult(
            specialist_type=specialist_type,
            success=False,
            response=f"Specialist prompt not found for {specialist_type.display_name}",
            metadata={"error": "prompt_not_found"},
        )

    # Build the context
    context = SpecialistContext(
        specialist_type=specialist_type,
        request=request,
        files=files or [],
        code_snippets=code_snippets or {},
        additional_context=additional_context,
        spec_dir=spec_dir,
    )

    # Build the full input
    full_input = _build_specialist_input(context, prompt)

    # Execute the specialist (using custom function or placeholder)
    if execute_fn is not None:
        try:
            response = await execute_fn(prompt, full_input)
            return SpecialistResult(
                specialist_type=specialist_type,
                success=True,
                response=response,
                metadata={
                    "files_analyzed": len(context.files),
                    "code_snippets_analyzed": len(context.code_snippets),
                },
            )
        except Exception as e:
            return SpecialistResult(
                specialist_type=specialist_type,
                success=False,
                response=f"Error during specialist execution: {e}",
                metadata={"error": str(e)},
            )

    # Placeholder implementation when no execute_fn is provided
    # In a real implementation, this would invoke the Claude agent
    return SpecialistResult(
        specialist_type=specialist_type,
        success=True,
        response=(
            f"[Placeholder] {specialist_type.display_name} invoked with request: "
            f"{request[:100]}..."
            if len(request) > 100
            else f"[Placeholder] {specialist_type.display_name} invoked with request: {request}"
        ),
        recommendations=[
            "Integrate with Claude Agent SDK for actual specialist execution",
            "Connect to inter-agent messaging for result sharing",
        ],
        metadata={
            "placeholder": True,
            "prompt_loaded": True,
            "prompt_length": len(prompt),
            "input_length": len(full_input),
        },
    )


async def invoke_architect(
    request: str,
    **kwargs: Any,
) -> SpecialistResult:
    """Convenience function to invoke the Architect specialist.

    Args:
        request: The architecture question or review request.
        **kwargs: Additional arguments passed to invoke_specialist.

    Returns:
        SpecialistResult with architecture recommendations.
    """
    return await invoke_specialist(SpecialistType.ARCHITECT, request, **kwargs)


async def invoke_code_reviewer(
    request: str,
    **kwargs: Any,
) -> SpecialistResult:
    """Convenience function to invoke the Code Reviewer specialist.

    Args:
        request: The code review request.
        **kwargs: Additional arguments passed to invoke_specialist.

    Returns:
        SpecialistResult with code review feedback.
    """
    return await invoke_specialist(SpecialistType.CODE_REVIEWER, request, **kwargs)


async def invoke_security_reviewer(
    request: str,
    **kwargs: Any,
) -> SpecialistResult:
    """Convenience function to invoke the Security Reviewer specialist.

    Args:
        request: The security review request.
        **kwargs: Additional arguments passed to invoke_specialist.

    Returns:
        SpecialistResult with security findings and recommendations.
    """
    return await invoke_specialist(SpecialistType.SECURITY_REVIEWER, request, **kwargs)


# Export public API
__all__ = [
    "SpecialistType",
    "SpecialistContext",
    "SpecialistResult",
    "invoke_specialist",
    "invoke_architect",
    "invoke_code_reviewer",
    "invoke_security_reviewer",
    "list_available_specialists",
    "get_specialist_prompt",
]
