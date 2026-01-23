"""MCP server for inter-agent communication and shared context.

This module provides MCP tools for agent-to-agent messaging, architecture
decision recording, and findings management in the Auto-Claude system.

CRITICAL: This is an MCP STDIO server. NEVER write to stdout (corrupts JSON-RPC).
All logging must go to stderr.
"""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Configure logging to stderr to avoid stdout contamination in STDIO MCP servers
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)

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


# ============================================================================
# Data Structures
# ============================================================================


@dataclass
class AgentMessage:
    """Represents a message sent between agents."""

    id: str
    from_agent: str
    to_agent: str
    message_type: str  # "request", "response", "notification", "broadcast"
    subject: str
    content: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    priority: str = "normal"  # "low", "normal", "high", "urgent"
    read: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ArchitectureDecision:
    """Represents an architecture decision record (ADR)."""

    id: str
    title: str
    context: str
    decision: str
    consequences: str
    status: str  # "proposed", "accepted", "deprecated", "superseded"
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    author: str = ""
    related_decisions: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


@dataclass
class Finding:
    """Represents a finding or discovery during development."""

    id: str
    category: str  # "bug", "improvement", "security", "performance", "documentation"
    severity: str  # "info", "low", "medium", "high", "critical"
    title: str
    description: str
    location: str  # file path or component
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    author: str = ""
    status: str = "open"  # "open", "acknowledged", "fixed", "wontfix"
    related_findings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


# ============================================================================
# Storage Helpers
# ============================================================================


def _get_backend_dir() -> Path:
    """Get the backend directory path.

    Returns:
        Path to the backend directory (apps/backend)
    """
    return Path(__file__).parent.parent


def _get_data_dir() -> Path:
    """Get the data directory for agent communication storage.

    Returns:
        Path to the data directory
    """
    data_dir = _get_backend_dir() / "data" / "agent_context"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir


def _get_messages_path() -> Path:
    """Get the path to messages storage file."""
    return _get_data_dir() / "messages.json"


def _get_decisions_path() -> Path:
    """Get the path to architecture decisions storage file."""
    return _get_data_dir() / "architecture_decisions.json"


def _get_findings_path() -> Path:
    """Get the path to findings storage file."""
    return _get_data_dir() / "findings.json"


def _load_json_file(path: Path, default: Any = None) -> Any:
    """Load a JSON file safely.

    Args:
        path: Path to the JSON file
        default: Default value if file doesn't exist or is invalid

    Returns:
        Parsed JSON content or default value
    """
    if default is None:
        default = []

    if path.exists():
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Failed to load %s: %s", path.name, e)
    return default


def _save_json_file(path: Path, data: Any) -> bool:
    """Save data to a JSON file.

    Args:
        path: Path to the JSON file
        data: Data to save

    Returns:
        True if saved successfully, False otherwise
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, default=str)
        return True
    except OSError as e:
        logger.error("Failed to save %s: %s", path.name, e)
        return False


def _generate_id(prefix: str) -> str:
    """Generate a unique ID with a prefix.

    Args:
        prefix: The prefix for the ID (e.g., "msg", "adr", "find")

    Returns:
        A unique ID string
    """
    import uuid

    return f"{prefix}-{uuid.uuid4().hex[:8]}"


# ============================================================================
# Message Tools
# ============================================================================


@tool(
    "agent_send_message",
    "Send a message from one agent to another for inter-agent communication. Supports request/response patterns, notifications, and broadcasts.",
    {
        "to_agent": str,
        "subject": str,
        "content": str,
        "message_type": str,
        "priority": str,
        "from_agent": str,
    },
)
async def agent_send_message(args: dict[str, Any]) -> dict[str, Any]:
    """Send a message between agents.

    Args:
        args: A dict containing:
            - to_agent (str): Target agent ID (or "all" for broadcast)
            - subject (str): Message subject
            - content (str): Message content
            - message_type (str, optional): "request", "response", "notification", "broadcast" (default: "notification")
            - priority (str, optional): "low", "normal", "high", "urgent" (default: "normal")
            - from_agent (str, optional): Source agent ID (default: "coder")

    Returns:
        A dict in MCP content format with send result
    """
    to_agent = args.get("to_agent", "")
    subject = args.get("subject", "")
    content = args.get("content", "")
    message_type = args.get("message_type", "notification")
    priority = args.get("priority", "normal")
    from_agent = args.get("from_agent", "coder")

    # Validate required fields
    if not to_agent:
        return {"content": [{"type": "text", "text": "Error: to_agent is required"}]}
    if not subject:
        return {"content": [{"type": "text", "text": "Error: subject is required"}]}
    if not content:
        return {"content": [{"type": "text", "text": "Error: content is required"}]}

    # Validate message_type
    valid_types = ["request", "response", "notification", "broadcast"]
    if message_type not in valid_types:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: message_type must be one of {valid_types}",
                }
            ]
        }

    # Validate priority
    valid_priorities = ["low", "normal", "high", "urgent"]
    if priority not in valid_priorities:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: priority must be one of {valid_priorities}",
                }
            ]
        }

    # Load existing messages
    messages = _load_json_file(_get_messages_path(), [])

    # Create new message
    message = AgentMessage(
        id=_generate_id("msg"),
        from_agent=from_agent,
        to_agent=to_agent,
        message_type=message_type,
        subject=subject,
        content=content,
        priority=priority,
    )

    messages.append(asdict(message))

    # Save messages
    if not _save_json_file(_get_messages_path(), messages):
        return {
            "content": [{"type": "text", "text": "Error: Failed to save message"}]
        }

    logger.info(
        "Message sent: %s -> %s (%s)", from_agent, to_agent, message.id
    )

    priority_emoji = {
        "low": "⬜",
        "normal": "🟦",
        "high": "🟧",
        "urgent": "🟥",
    }.get(priority, "🟦")

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"✅ Message sent successfully\n\n"
                    f"**ID:** {message.id}\n"
                    f"**From:** {from_agent}\n"
                    f"**To:** {to_agent}\n"
                    f"**Type:** {message_type}\n"
                    f"**Priority:** {priority_emoji} {priority}\n"
                    f"**Subject:** {subject}\n"
                    f"**Time:** {message.timestamp}\n"
                ),
            }
        ]
    }


@tool(
    "agent_get_messages",
    "Retrieve messages for a specific agent, optionally filtered by type, priority, or read status.",
    {
        "agent_id": str,
        "message_type": str,
        "priority": str,
        "unread_only": bool,
        "limit": int,
    },
)
async def agent_get_messages(args: dict[str, Any]) -> dict[str, Any]:
    """Get messages for a specific agent.

    Args:
        args: A dict containing:
            - agent_id (str): The agent ID to get messages for (required)
            - message_type (str, optional): Filter by message type
            - priority (str, optional): Filter by priority
            - unread_only (bool, optional): Only return unread messages (default: False)
            - limit (int, optional): Maximum messages to return (default: 20)

    Returns:
        A dict in MCP content format with messages
    """
    agent_id = args.get("agent_id", "")
    message_type = args.get("message_type")
    priority = args.get("priority")
    unread_only = args.get("unread_only", False)
    limit = args.get("limit", 20)

    if isinstance(unread_only, str):
        unread_only = unread_only.lower() in ("true", "1", "yes")

    if isinstance(limit, str):
        try:
            limit = int(limit)
        except ValueError:
            limit = 20

    if not agent_id:
        return {"content": [{"type": "text", "text": "Error: agent_id is required"}]}

    # Load messages
    messages = _load_json_file(_get_messages_path(), [])

    # Filter messages
    filtered = []
    for msg in messages:
        # Check recipient (to_agent or broadcast)
        if msg.get("to_agent") != agent_id and msg.get("to_agent") != "all":
            continue

        # Apply filters
        if message_type and msg.get("message_type") != message_type:
            continue
        if priority and msg.get("priority") != priority:
            continue
        if unread_only and msg.get("read", False):
            continue

        filtered.append(msg)

    # Sort by timestamp (newest first) and apply limit
    filtered.sort(key=lambda m: m.get("timestamp", ""), reverse=True)
    filtered = filtered[:limit]

    if not filtered:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"No messages found for agent '{agent_id}'",
                }
            ]
        }

    # Format response
    result_text = f"📬 Found {len(filtered)} message(s) for '{agent_id}':\n\n"

    for msg in filtered:
        read_status = "📖" if msg.get("read") else "📩"
        priority_emoji = {
            "low": "⬜",
            "normal": "🟦",
            "high": "🟧",
            "urgent": "🟥",
        }.get(msg.get("priority", "normal"), "🟦")

        result_text += (
            f"### {read_status} {msg.get('subject', 'No subject')}\n"
            f"- **ID:** {msg.get('id')}\n"
            f"- **From:** {msg.get('from_agent')}\n"
            f"- **Type:** {msg.get('message_type')} | **Priority:** {priority_emoji} {msg.get('priority')}\n"
            f"- **Time:** {msg.get('timestamp')}\n"
            f"- **Content:** {msg.get('content', '')[:200]}{'...' if len(msg.get('content', '')) > 200 else ''}\n\n"
        )

    return {"content": [{"type": "text", "text": result_text}]}


# ============================================================================
# Architecture Decision Tools
# ============================================================================


@tool(
    "record_architecture_decision",
    "Record an architecture decision (ADR) for the project. Use this to document important design choices, their context, and consequences.",
    {
        "title": str,
        "context": str,
        "decision": str,
        "consequences": str,
        "status": str,
        "author": str,
        "tags": str,
    },
)
async def record_architecture_decision(args: dict[str, Any]) -> dict[str, Any]:
    """Record an architecture decision.

    Args:
        args: A dict containing:
            - title (str): Title of the decision (required)
            - context (str): The context/problem that led to this decision (required)
            - decision (str): The decision that was made (required)
            - consequences (str): The consequences of this decision (required)
            - status (str, optional): "proposed", "accepted", "deprecated", "superseded" (default: "accepted")
            - author (str, optional): Who made the decision
            - tags (str, optional): Comma-separated tags for categorization

    Returns:
        A dict in MCP content format with the recorded decision
    """
    title = args.get("title", "")
    context = args.get("context", "")
    decision = args.get("decision", "")
    consequences = args.get("consequences", "")
    status = args.get("status", "accepted")
    author = args.get("author", "")
    tags_str = args.get("tags", "")

    # Validate required fields
    if not title:
        return {"content": [{"type": "text", "text": "Error: title is required"}]}
    if not context:
        return {"content": [{"type": "text", "text": "Error: context is required"}]}
    if not decision:
        return {"content": [{"type": "text", "text": "Error: decision is required"}]}
    if not consequences:
        return {
            "content": [{"type": "text", "text": "Error: consequences is required"}]
        }

    # Validate status
    valid_statuses = ["proposed", "accepted", "deprecated", "superseded"]
    if status not in valid_statuses:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: status must be one of {valid_statuses}",
                }
            ]
        }

    # Parse tags
    tags = (
        [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else []
    )

    # Load existing decisions
    decisions = _load_json_file(_get_decisions_path(), [])

    # Create new decision
    adr = ArchitectureDecision(
        id=_generate_id("adr"),
        title=title,
        context=context,
        decision=decision,
        consequences=consequences,
        status=status,
        author=author,
        tags=tags,
    )

    decisions.append(asdict(adr))

    # Save decisions
    if not _save_json_file(_get_decisions_path(), decisions):
        return {
            "content": [
                {"type": "text", "text": "Error: Failed to save architecture decision"}
            ]
        }

    logger.info("Architecture decision recorded: %s (%s)", title, adr.id)

    status_emoji = {
        "proposed": "📝",
        "accepted": "✅",
        "deprecated": "⚠️",
        "superseded": "🔄",
    }.get(status, "📝")

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"{status_emoji} Architecture Decision Recorded\n\n"
                    f"**ID:** {adr.id}\n"
                    f"**Title:** {title}\n"
                    f"**Status:** {status}\n"
                    f"**Author:** {author or 'Not specified'}\n"
                    f"**Tags:** {', '.join(tags) if tags else 'None'}\n"
                    f"**Time:** {adr.timestamp}\n\n"
                    f"## Context\n{context}\n\n"
                    f"## Decision\n{decision}\n\n"
                    f"## Consequences\n{consequences}\n"
                ),
            }
        ]
    }


@tool(
    "query_architecture",
    "Query recorded architecture decisions. Search by title, tags, status, or get all decisions.",
    {
        "query": str,
        "tags": str,
        "status": str,
        "limit": int,
    },
)
async def query_architecture(args: dict[str, Any]) -> dict[str, Any]:
    """Query architecture decisions.

    Args:
        args: A dict containing:
            - query (str, optional): Search text in title, context, or decision
            - tags (str, optional): Comma-separated tags to filter by
            - status (str, optional): Filter by status
            - limit (int, optional): Maximum results to return (default: 10)

    Returns:
        A dict in MCP content format with matching decisions
    """
    query = args.get("query", "").lower()
    tags_str = args.get("tags", "")
    status = args.get("status", "")
    limit = args.get("limit", 10)

    if isinstance(limit, str):
        try:
            limit = int(limit)
        except ValueError:
            limit = 10

    # Parse tags
    filter_tags = (
        [t.strip().lower() for t in tags_str.split(",") if t.strip()]
        if tags_str
        else []
    )

    # Load decisions
    decisions = _load_json_file(_get_decisions_path(), [])

    # Filter decisions
    filtered = []
    for adr in decisions:
        # Text search
        if query:
            searchable = (
                f"{adr.get('title', '')} {adr.get('context', '')} "
                f"{adr.get('decision', '')} {adr.get('consequences', '')}"
            ).lower()
            if query not in searchable:
                continue

        # Tag filter
        if filter_tags:
            adr_tags = [t.lower() for t in adr.get("tags", [])]
            if not any(tag in adr_tags for tag in filter_tags):
                continue

        # Status filter
        if status and adr.get("status") != status:
            continue

        filtered.append(adr)

    # Sort by timestamp (newest first) and apply limit
    filtered.sort(key=lambda d: d.get("timestamp", ""), reverse=True)
    filtered = filtered[:limit]

    if not filtered:
        return {
            "content": [
                {
                    "type": "text",
                    "text": "No architecture decisions found matching the criteria.",
                }
            ]
        }

    # Format response
    result_text = f"📚 Found {len(filtered)} architecture decision(s):\n\n"

    for adr in filtered:
        status_emoji = {
            "proposed": "📝",
            "accepted": "✅",
            "deprecated": "⚠️",
            "superseded": "🔄",
        }.get(adr.get("status", ""), "📝")

        result_text += (
            f"### {status_emoji} {adr.get('title', 'Untitled')}\n"
            f"- **ID:** {adr.get('id')}\n"
            f"- **Status:** {adr.get('status')}\n"
            f"- **Tags:** {', '.join(adr.get('tags', [])) or 'None'}\n"
            f"- **Author:** {adr.get('author') or 'Not specified'}\n"
            f"- **Time:** {adr.get('timestamp')}\n\n"
            f"**Context:** {adr.get('context', '')[:150]}{'...' if len(adr.get('context', '')) > 150 else ''}\n\n"
            f"**Decision:** {adr.get('decision', '')[:150]}{'...' if len(adr.get('decision', '')) > 150 else ''}\n\n"
            "---\n\n"
        )

    return {"content": [{"type": "text", "text": result_text}]}


# ============================================================================
# Findings Tools
# ============================================================================


@tool(
    "add_finding",
    "Record a finding or discovery during development. Use for bugs, improvements, security issues, performance concerns, or documentation needs.",
    {
        "category": str,
        "severity": str,
        "title": str,
        "description": str,
        "location": str,
        "author": str,
    },
)
async def add_finding(args: dict[str, Any]) -> dict[str, Any]:
    """Add a new finding.

    Args:
        args: A dict containing:
            - category (str): "bug", "improvement", "security", "performance", "documentation" (required)
            - severity (str): "info", "low", "medium", "high", "critical" (required)
            - title (str): Title of the finding (required)
            - description (str): Detailed description (required)
            - location (str): File path or component location (required)
            - author (str, optional): Who found this

    Returns:
        A dict in MCP content format with the recorded finding
    """
    category = args.get("category", "")
    severity = args.get("severity", "")
    title = args.get("title", "")
    description = args.get("description", "")
    location = args.get("location", "")
    author = args.get("author", "")

    # Validate required fields
    if not category:
        return {"content": [{"type": "text", "text": "Error: category is required"}]}
    if not severity:
        return {"content": [{"type": "text", "text": "Error: severity is required"}]}
    if not title:
        return {"content": [{"type": "text", "text": "Error: title is required"}]}
    if not description:
        return {"content": [{"type": "text", "text": "Error: description is required"}]}
    if not location:
        return {"content": [{"type": "text", "text": "Error: location is required"}]}

    # Validate category
    valid_categories = ["bug", "improvement", "security", "performance", "documentation"]
    if category not in valid_categories:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: category must be one of {valid_categories}",
                }
            ]
        }

    # Validate severity
    valid_severities = ["info", "low", "medium", "high", "critical"]
    if severity not in valid_severities:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: severity must be one of {valid_severities}",
                }
            ]
        }

    # Load existing findings
    findings = _load_json_file(_get_findings_path(), [])

    # Create new finding
    finding = Finding(
        id=_generate_id("find"),
        category=category,
        severity=severity,
        title=title,
        description=description,
        location=location,
        author=author,
    )

    findings.append(asdict(finding))

    # Save findings
    if not _save_json_file(_get_findings_path(), findings):
        return {
            "content": [{"type": "text", "text": "Error: Failed to save finding"}]
        }

    logger.info("Finding added: %s (%s)", title, finding.id)

    category_emoji = {
        "bug": "🐛",
        "improvement": "💡",
        "security": "🔐",
        "performance": "⚡",
        "documentation": "📝",
    }.get(category, "📋")

    severity_emoji = {
        "info": "ℹ️",
        "low": "🟢",
        "medium": "🟡",
        "high": "🟠",
        "critical": "🔴",
    }.get(severity, "⚪")

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"{category_emoji} Finding Recorded\n\n"
                    f"**ID:** {finding.id}\n"
                    f"**Title:** {title}\n"
                    f"**Category:** {category}\n"
                    f"**Severity:** {severity_emoji} {severity}\n"
                    f"**Location:** {location}\n"
                    f"**Author:** {author or 'Not specified'}\n"
                    f"**Status:** open\n"
                    f"**Time:** {finding.timestamp}\n\n"
                    f"## Description\n{description}\n"
                ),
            }
        ]
    }


@tool(
    "get_findings",
    "Retrieve findings, optionally filtered by category, severity, or status.",
    {
        "category": str,
        "severity": str,
        "status": str,
        "location": str,
        "limit": int,
    },
)
async def get_findings(args: dict[str, Any]) -> dict[str, Any]:
    """Get findings with optional filters.

    Args:
        args: A dict containing:
            - category (str, optional): Filter by category
            - severity (str, optional): Filter by severity
            - status (str, optional): Filter by status ("open", "acknowledged", "fixed", "wontfix")
            - location (str, optional): Filter by location (partial match)
            - limit (int, optional): Maximum results (default: 20)

    Returns:
        A dict in MCP content format with matching findings
    """
    category = args.get("category", "")
    severity = args.get("severity", "")
    status = args.get("status", "")
    location = args.get("location", "").lower()
    limit = args.get("limit", 20)

    if isinstance(limit, str):
        try:
            limit = int(limit)
        except ValueError:
            limit = 20

    # Load findings
    findings = _load_json_file(_get_findings_path(), [])

    # Filter findings
    filtered = []
    for finding in findings:
        if category and finding.get("category") != category:
            continue
        if severity and finding.get("severity") != severity:
            continue
        if status and finding.get("status") != status:
            continue
        if location and location not in finding.get("location", "").lower():
            continue

        filtered.append(finding)

    # Sort by severity (critical first) then timestamp
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    filtered.sort(
        key=lambda f: (
            severity_order.get(f.get("severity", "info"), 5),
            f.get("timestamp", ""),
        )
    )
    filtered = filtered[:limit]

    if not filtered:
        return {
            "content": [
                {"type": "text", "text": "No findings found matching the criteria."}
            ]
        }

    # Format response
    result_text = f"🔍 Found {len(filtered)} finding(s):\n\n"

    for finding in filtered:
        category_emoji = {
            "bug": "🐛",
            "improvement": "💡",
            "security": "🔐",
            "performance": "⚡",
            "documentation": "📝",
        }.get(finding.get("category", ""), "📋")

        severity_emoji = {
            "info": "ℹ️",
            "low": "🟢",
            "medium": "🟡",
            "high": "🟠",
            "critical": "🔴",
        }.get(finding.get("severity", ""), "⚪")

        status_emoji = {
            "open": "🔓",
            "acknowledged": "👀",
            "fixed": "✅",
            "wontfix": "🚫",
        }.get(finding.get("status", "open"), "🔓")

        result_text += (
            f"### {category_emoji} {finding.get('title', 'Untitled')}\n"
            f"- **ID:** {finding.get('id')}\n"
            f"- **Severity:** {severity_emoji} {finding.get('severity')}\n"
            f"- **Status:** {status_emoji} {finding.get('status', 'open')}\n"
            f"- **Location:** `{finding.get('location', 'Unknown')}`\n"
            f"- **Author:** {finding.get('author') or 'Not specified'}\n"
            f"- **Time:** {finding.get('timestamp')}\n\n"
            f"**Description:** {finding.get('description', '')[:200]}{'...' if len(finding.get('description', '')) > 200 else ''}\n\n"
            "---\n\n"
        )

    return {"content": [{"type": "text", "text": result_text}]}


@tool(
    "update_finding_status",
    "Update the status of a finding.",
    {"finding_id": str, "status": str, "notes": str},
)
async def update_finding_status(args: dict[str, Any]) -> dict[str, Any]:
    """Update the status of a finding.

    Args:
        args: A dict containing:
            - finding_id (str): The ID of the finding to update (required)
            - status (str): New status: "open", "acknowledged", "fixed", "wontfix" (required)
            - notes (str, optional): Notes about the status change

    Returns:
        A dict in MCP content format with update result
    """
    finding_id = args.get("finding_id", "")
    status = args.get("status", "")
    notes = args.get("notes", "")

    if not finding_id:
        return {"content": [{"type": "text", "text": "Error: finding_id is required"}]}
    if not status:
        return {"content": [{"type": "text", "text": "Error: status is required"}]}

    # Validate status
    valid_statuses = ["open", "acknowledged", "fixed", "wontfix"]
    if status not in valid_statuses:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: status must be one of {valid_statuses}",
                }
            ]
        }

    # Load findings
    findings = _load_json_file(_get_findings_path(), [])

    # Find and update the finding
    updated = False
    for finding in findings:
        if finding.get("id") == finding_id:
            old_status = finding.get("status", "open")
            finding["status"] = status
            if notes:
                finding.setdefault("metadata", {})["status_notes"] = notes
                finding["metadata"]["status_changed_at"] = datetime.now(
                    timezone.utc
                ).isoformat()
            updated = True
            break

    if not updated:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: Finding with ID '{finding_id}' not found",
                }
            ]
        }

    # Save findings
    if not _save_json_file(_get_findings_path(), findings):
        return {
            "content": [{"type": "text", "text": "Error: Failed to save finding update"}]
        }

    logger.info("Finding status updated: %s -> %s", finding_id, status)

    status_emoji = {
        "open": "🔓",
        "acknowledged": "👀",
        "fixed": "✅",
        "wontfix": "🚫",
    }.get(status, "🔓")

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"✅ Finding status updated\n\n"
                    f"**ID:** {finding_id}\n"
                    f"**Old Status:** {old_status}\n"
                    f"**New Status:** {status_emoji} {status}\n"
                    + (f"**Notes:** {notes}\n" if notes else "")
                ),
            }
        ]
    }


# Export all tool functions
__all__ = [
    "agent_send_message",
    "agent_get_messages",
    "record_architecture_decision",
    "query_architecture",
    "add_finding",
    "get_findings",
    "update_finding_status",
]
