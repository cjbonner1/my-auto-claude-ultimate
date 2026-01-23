"""MCP server for skill CRUD operations.

This module provides MCP tools for managing skills in the Auto-Claude system.
Skills are markdown files stored in the skills/ directory, with configuration
managed in config/skill_rules.json.

CRITICAL: This is an MCP STDIO server. NEVER write to stdout (corrupts JSON-RPC).
All logging must go to stderr.
"""

from __future__ import annotations

import json
import logging
import sys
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


def _get_backend_dir() -> Path:
    """Get the backend directory path.

    Returns:
        Path to the backend directory (apps/backend)
    """
    return Path(__file__).parent.parent


def _get_skills_dir() -> Path:
    """Get the skills directory path.

    Returns:
        Path to the skills directory
    """
    return _get_backend_dir() / "skills"


def _get_config_path() -> Path:
    """Get the path to skill_rules.json.

    Returns:
        Path to skill_rules.json
    """
    return _get_backend_dir() / "config" / "skill_rules.json"


def _load_skill_rules() -> dict[str, Any]:
    """Load skill rules from skill_rules.json.

    Returns:
        The skill rules configuration, or empty dict with defaults on error
    """
    config_path = _get_config_path()
    if config_path.exists():
        try:
            with open(config_path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logger.error("Failed to load skill_rules.json: %s", e)
    return {
        "version": "1.0",
        "description": "Skill matching rules for conditional prompt injection",
        "skills": [],
        "global_settings": {
            "max_skills_per_context": 5,
            "case_sensitive_keywords": False,
            "match_partial_keywords": True,
            "log_skill_matches": True,
        },
        "contexts": {},
    }


def _save_skill_rules(rules: dict[str, Any]) -> bool:
    """Save skill rules to skill_rules.json.

    Args:
        rules: The skill rules configuration to save

    Returns:
        True if saved successfully, False otherwise
    """
    config_path = _get_config_path()
    try:
        # Ensure config directory exists
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(rules, f, indent=2)
        return True
    except OSError as e:
        logger.error("Failed to save skill_rules.json: %s", e)
        return False


def _get_skill_by_id(rules: dict[str, Any], skill_id: str) -> dict[str, Any] | None:
    """Find a skill by its ID.

    Args:
        rules: The skill rules configuration
        skill_id: The skill ID to find

    Returns:
        The skill dict if found, None otherwise
    """
    for skill in rules.get("skills", []):
        if skill.get("id") == skill_id:
            return skill
    return None


def _sanitize_filename(name: str) -> str:
    """Convert a skill name to a safe filename.

    Args:
        name: The skill name

    Returns:
        A safe filename (lowercase, hyphenated, .md extension)
    """
    # Convert to lowercase, replace spaces and underscores with hyphens
    filename = name.lower().replace(" ", "-").replace("_", "-")
    # Remove any characters that aren't alphanumeric or hyphens
    filename = "".join(c for c in filename if c.isalnum() or c == "-")
    # Remove consecutive hyphens
    while "--" in filename:
        filename = filename.replace("--", "-")
    # Strip leading/trailing hyphens
    filename = filename.strip("-")
    # Add .md extension if not present
    if not filename.endswith(".md"):
        filename = f"{filename}.md"
    return filename


@tool(
    "skill_list",
    "List all available skills with their metadata including id, name, description, enabled status, and priority.",
    {},
)
async def skill_list(args: dict[str, Any]) -> dict[str, Any]:
    """List all available skills with their metadata.

    Args:
        args: Empty dict (no parameters required)

    Returns:
        A dict in MCP content format with a list of all skills
    """
    rules = _load_skill_rules()
    skills_list = []

    for skill in rules.get("skills", []):
        # Also check if the skill file exists
        skill_file = skill.get("file", "")
        file_path = _get_skills_dir() / skill_file
        file_exists = file_path.exists() if skill_file else False

        skills_list.append(
            {
                "id": skill.get("id", ""),
                "name": skill.get("name", ""),
                "description": skill.get("description", ""),
                "enabled": skill.get("enabled", True),
                "priority": skill.get("priority", 0),
                "file": skill_file,
                "file_exists": file_exists,
            }
        )

    if not skills_list:
        return {
            "content": [
                {
                    "type": "text",
                    "text": "No skills found. Use skill_create to add new skills.",
                }
            ]
        }

    # Format as readable text
    result_text = f"Found {len(skills_list)} skill(s):\n\n"
    for skill in skills_list:
        status = "✅ enabled" if skill["enabled"] else "❌ disabled"
        file_status = "📄 file exists" if skill["file_exists"] else "⚠️ file missing"
        result_text += (
            f"### {skill['name']} ({skill['id']})\n"
            f"- Description: {skill['description']}\n"
            f"- Priority: {skill['priority']}\n"
            f"- Status: {status}, {file_status}\n"
            f"- File: {skill['file']}\n\n"
        )

    return {"content": [{"type": "text", "text": result_text}]}


@tool(
    "skill_read",
    "Read the content and metadata of a specific skill by its ID.",
    {"skill_id": str},
)
async def skill_read(args: dict[str, Any]) -> dict[str, Any]:
    """Read the content and metadata of a specific skill.

    Args:
        args: A dict containing:
            - skill_id (str): The ID of the skill to read

    Returns:
        A dict in MCP content format with skill content and metadata
    """
    skill_id = args.get("skill_id", "")

    if not skill_id:
        return {
            "content": [
                {
                    "type": "text",
                    "text": "Error: skill_id is required",
                }
            ]
        }

    rules = _load_skill_rules()
    skill = _get_skill_by_id(rules, skill_id)

    if not skill:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: Skill with ID '{skill_id}' not found",
                }
            ]
        }

    # Load skill content from file
    skill_file = skill.get("file", "")
    content = ""
    file_exists = False

    if skill_file:
        file_path = _get_skills_dir() / skill_file
        if file_path.exists():
            file_exists = True
            try:
                with open(file_path, encoding="utf-8") as f:
                    content = f.read()
            except OSError as e:
                content = f"Error reading file: {e}"

    # Format response
    status = "✅ enabled" if skill.get("enabled", True) else "❌ disabled"
    rules_info = skill.get("rules", {})

    result_text = (
        f"# Skill: {skill.get('name', skill_id)}\n\n"
        f"**ID:** {skill_id}\n"
        f"**Description:** {skill.get('description', 'No description')}\n"
        f"**Priority:** {skill.get('priority', 0)}\n"
        f"**Status:** {status}\n"
        f"**File:** {skill_file} ({'exists' if file_exists else 'missing'})\n\n"
        f"## Matching Rules\n"
        f"- Match type: {rules_info.get('match_type', 'any')}\n"
        f"- Agent types: {', '.join(rules_info.get('agent_types', [])) or 'any'}\n"
        f"- File patterns: {', '.join(rules_info.get('file_patterns', [])[:5]) or 'none'}\n"
        f"- Keywords: {', '.join(rules_info.get('keywords', [])[:10]) or 'none'}\n\n"
        f"## Content\n\n"
        f"```markdown\n{content}\n```\n"
    )

    return {"content": [{"type": "text", "text": result_text}]}


@tool(
    "skill_create",
    "Create a new skill with specified content and matching rules.",
    {
        "skill_id": str,
        "name": str,
        "description": str,
        "content": str,
        "priority": int,
        "agent_types": str,
        "file_patterns": str,
        "keywords": str,
    },
)
async def skill_create(args: dict[str, Any]) -> dict[str, Any]:
    """Create a new skill with content and matching rules.

    Args:
        args: A dict containing:
            - skill_id (str): Unique identifier for the skill
            - name (str): Human-readable name
            - description (str): Description of the skill
            - content (str): The skill markdown content
            - priority (int, optional): Priority for ordering (default: 50)
            - agent_types (str, optional): Comma-separated agent types (e.g., "coder,qa")
            - file_patterns (str, optional): Comma-separated file patterns (e.g., "*.py,*.ts")
            - keywords (str, optional): Comma-separated keywords (e.g., "api,backend")

    Returns:
        A dict in MCP content format with creation result
    """
    skill_id = args.get("skill_id", "")
    name = args.get("name", "")
    description = args.get("description", "")
    content = args.get("content", "")

    # Validate required fields
    if not skill_id:
        return {"content": [{"type": "text", "text": "Error: skill_id is required"}]}
    if not name:
        return {"content": [{"type": "text", "text": "Error: name is required"}]}
    if not content:
        return {"content": [{"type": "text", "text": "Error: content is required"}]}

    rules = _load_skill_rules()

    # Check if skill already exists
    if _get_skill_by_id(rules, skill_id):
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: Skill with ID '{skill_id}' already exists. Use skill_update to modify it.",
                }
            ]
        }

    # Parse optional fields
    priority = args.get("priority", 50)
    if isinstance(priority, str):
        try:
            priority = int(priority)
        except ValueError:
            priority = 50

    agent_types_str = args.get("agent_types", "")
    agent_types = (
        [at.strip() for at in agent_types_str.split(",") if at.strip()]
        if agent_types_str
        else []
    )

    file_patterns_str = args.get("file_patterns", "")
    file_patterns = (
        [fp.strip() for fp in file_patterns_str.split(",") if fp.strip()]
        if file_patterns_str
        else []
    )

    keywords_str = args.get("keywords", "")
    keywords = (
        [kw.strip() for kw in keywords_str.split(",") if kw.strip()]
        if keywords_str
        else []
    )

    # Generate filename from name
    filename = _sanitize_filename(name)

    # Create skill markdown file
    skills_dir = _get_skills_dir()
    skills_dir.mkdir(parents=True, exist_ok=True)
    skill_file_path = skills_dir / filename

    try:
        with open(skill_file_path, "w", encoding="utf-8") as f:
            f.write(content)
    except OSError as e:
        return {
            "content": [
                {"type": "text", "text": f"Error: Failed to write skill file: {e}"}
            ]
        }

    # Create skill entry in rules
    new_skill = {
        "id": skill_id,
        "file": filename,
        "name": name,
        "description": description,
        "priority": priority,
        "enabled": True,
        "rules": {
            "match_type": "any",
            "agent_types": agent_types,
            "file_patterns": file_patterns,
            "keywords": keywords,
            "exclude_contexts": [],
        },
    }

    # Add to skills list
    rules.setdefault("skills", []).append(new_skill)

    # Save updated rules
    if not _save_skill_rules(rules):
        # Clean up: remove the created file
        try:
            skill_file_path.unlink()
        except OSError:
            pass
        return {
            "content": [
                {"type": "text", "text": "Error: Failed to save skill_rules.json"}
            ]
        }

    logger.info("Created skill: %s (%s)", name, skill_id)

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"✅ Successfully created skill '{name}' ({skill_id})\n\n"
                    f"- File: {filename}\n"
                    f"- Priority: {priority}\n"
                    f"- Agent types: {', '.join(agent_types) or 'any'}\n"
                    f"- File patterns: {', '.join(file_patterns) or 'none'}\n"
                    f"- Keywords: {', '.join(keywords) or 'none'}\n"
                ),
            }
        ]
    }


@tool(
    "skill_update",
    "Update an existing skill's content, metadata, or matching rules.",
    {
        "skill_id": str,
        "name": str,
        "description": str,
        "content": str,
        "priority": int,
        "enabled": bool,
        "agent_types": str,
        "file_patterns": str,
        "keywords": str,
    },
)
async def skill_update(args: dict[str, Any]) -> dict[str, Any]:
    """Update an existing skill.

    Args:
        args: A dict containing:
            - skill_id (str): ID of the skill to update (required)
            - name (str, optional): New name
            - description (str, optional): New description
            - content (str, optional): New markdown content
            - priority (int, optional): New priority
            - enabled (bool, optional): Enable/disable the skill
            - agent_types (str, optional): Comma-separated agent types
            - file_patterns (str, optional): Comma-separated file patterns
            - keywords (str, optional): Comma-separated keywords

    Returns:
        A dict in MCP content format with update result
    """
    skill_id = args.get("skill_id", "")

    if not skill_id:
        return {"content": [{"type": "text", "text": "Error: skill_id is required"}]}

    rules = _load_skill_rules()
    skill = _get_skill_by_id(rules, skill_id)

    if not skill:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: Skill with ID '{skill_id}' not found",
                }
            ]
        }

    updates_made = []

    # Update content if provided
    content = args.get("content")
    if content is not None and content != "":
        skill_file = skill.get("file", "")
        if skill_file:
            file_path = _get_skills_dir() / skill_file
            try:
                with open(file_path, "w", encoding="utf-8") as f:
                    f.write(content)
                updates_made.append("content")
            except OSError as e:
                return {
                    "content": [
                        {
                            "type": "text",
                            "text": f"Error: Failed to write content: {e}",
                        }
                    ]
                }

    # Update metadata fields
    if "name" in args and args["name"]:
        skill["name"] = args["name"]
        updates_made.append("name")

    if "description" in args and args["description"]:
        skill["description"] = args["description"]
        updates_made.append("description")

    if "priority" in args:
        priority = args["priority"]
        if isinstance(priority, str):
            try:
                priority = int(priority)
            except ValueError:
                priority = skill.get("priority", 50)
        skill["priority"] = priority
        updates_made.append("priority")

    if "enabled" in args:
        enabled = args["enabled"]
        if isinstance(enabled, str):
            enabled = enabled.lower() in ("true", "1", "yes")
        skill["enabled"] = enabled
        updates_made.append("enabled")

    # Update rules
    skill_rules = skill.setdefault("rules", {})

    if "agent_types" in args and args["agent_types"] is not None:
        agent_types_str = args["agent_types"]
        agent_types = (
            [at.strip() for at in agent_types_str.split(",") if at.strip()]
            if agent_types_str
            else []
        )
        skill_rules["agent_types"] = agent_types
        updates_made.append("agent_types")

    if "file_patterns" in args and args["file_patterns"] is not None:
        file_patterns_str = args["file_patterns"]
        file_patterns = (
            [fp.strip() for fp in file_patterns_str.split(",") if fp.strip()]
            if file_patterns_str
            else []
        )
        skill_rules["file_patterns"] = file_patterns
        updates_made.append("file_patterns")

    if "keywords" in args and args["keywords"] is not None:
        keywords_str = args["keywords"]
        keywords = (
            [kw.strip() for kw in keywords_str.split(",") if kw.strip()]
            if keywords_str
            else []
        )
        skill_rules["keywords"] = keywords
        updates_made.append("keywords")

    if not updates_made:
        return {
            "content": [
                {"type": "text", "text": "No updates provided. Skill unchanged."}
            ]
        }

    # Save updated rules
    if not _save_skill_rules(rules):
        return {
            "content": [
                {"type": "text", "text": "Error: Failed to save skill_rules.json"}
            ]
        }

    logger.info("Updated skill: %s - %s", skill_id, ", ".join(updates_made))

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"✅ Successfully updated skill '{skill.get('name', skill_id)}'\n\n"
                    f"Updated fields: {', '.join(updates_made)}"
                ),
            }
        ]
    }


@tool(
    "skill_delete",
    "Delete a skill by removing its file and configuration entry.",
    {"skill_id": str, "keep_file": bool},
)
async def skill_delete(args: dict[str, Any]) -> dict[str, Any]:
    """Delete a skill.

    Args:
        args: A dict containing:
            - skill_id (str): ID of the skill to delete (required)
            - keep_file (bool, optional): If True, keep the markdown file (default: False)

    Returns:
        A dict in MCP content format with deletion result
    """
    skill_id = args.get("skill_id", "")
    keep_file = args.get("keep_file", False)

    if isinstance(keep_file, str):
        keep_file = keep_file.lower() in ("true", "1", "yes")

    if not skill_id:
        return {"content": [{"type": "text", "text": "Error: skill_id is required"}]}

    rules = _load_skill_rules()
    skill = _get_skill_by_id(rules, skill_id)

    if not skill:
        return {
            "content": [
                {
                    "type": "text",
                    "text": f"Error: Skill with ID '{skill_id}' not found",
                }
            ]
        }

    skill_name = skill.get("name", skill_id)
    skill_file = skill.get("file", "")

    # Remove skill from rules
    rules["skills"] = [s for s in rules.get("skills", []) if s.get("id") != skill_id]

    # Save updated rules
    if not _save_skill_rules(rules):
        return {
            "content": [
                {"type": "text", "text": "Error: Failed to save skill_rules.json"}
            ]
        }

    # Delete skill file unless keep_file is True
    file_deleted = False
    if skill_file and not keep_file:
        file_path = _get_skills_dir() / skill_file
        if file_path.exists():
            try:
                file_path.unlink()
                file_deleted = True
            except OSError as e:
                logger.warning("Failed to delete skill file %s: %s", skill_file, e)

    logger.info("Deleted skill: %s (%s)", skill_name, skill_id)

    file_status = (
        "file deleted"
        if file_deleted
        else ("file kept" if keep_file else "file not found")
    )

    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"✅ Successfully deleted skill '{skill_name}' ({skill_id})\n\n"
                    f"- Configuration removed from skill_rules.json\n"
                    f"- File: {skill_file} ({file_status})"
                ),
            }
        ]
    }


# Export all tool functions
__all__ = [
    "skill_list",
    "skill_read",
    "skill_create",
    "skill_update",
    "skill_delete",
]
