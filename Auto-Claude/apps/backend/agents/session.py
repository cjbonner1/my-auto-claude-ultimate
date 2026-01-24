"""Agent session management for Auto-Claude.

This module provides session management for agent execution, including
OAuth error detection and graceful workflow pause functionality.

The session manager wraps agent execution and catches authentication
errors (HTTP 401), raising OAuthExpiredError to allow the workflow
to pause gracefully and prompt the user to re-authenticate.

Example usage:
    >>> from agents.session import run_agent_session, AgentSession
    >>> try:
    ...     result = await run_agent_session(
    ...         spec_dir=Path(".auto-claude/specs/001-task/"),
    ...         agent_type="coder",
    ...     )
    ... except OAuthExpiredError as e:
    ...     print(f"Please run /login to re-authenticate: {e}")
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Awaitable

# Import OAuth error handling from core
from core.auth import (
    OAuthExpiredError,
    is_oauth_error,
    create_oauth_error_from_response,
)


@dataclass
class SessionState:
    """State tracking for an agent session.

    Tracks session progress, errors, and pause state for resumption
    after authentication issues are resolved.

    Attributes:
        session_id: Unique identifier for this session
        spec_dir: Path to the spec directory
        agent_type: Type of agent running (coder, reviewer, etc.)
        started_at: When the session started
        paused_at: When the session was paused (if paused)
        is_paused: Whether the session is currently paused
        pause_reason: Why the session was paused
        last_subtask_id: ID of the last subtask being worked on
        completed_subtasks: List of completed subtask IDs
        error_count: Number of errors encountered
        oauth_errors: List of OAuth errors encountered
    """

    session_id: str
    spec_dir: Path
    agent_type: str
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    paused_at: datetime | None = None
    is_paused: bool = False
    pause_reason: str | None = None
    last_subtask_id: str | None = None
    completed_subtasks: list[str] = field(default_factory=list)
    error_count: int = 0
    oauth_errors: list[dict[str, Any]] = field(default_factory=list)

    def pause(self, reason: str) -> None:
        """Pause the session with a reason."""
        self.is_paused = True
        self.paused_at = datetime.now(timezone.utc)
        self.pause_reason = reason

    def resume(self) -> None:
        """Resume a paused session."""
        self.is_paused = False
        self.paused_at = None
        self.pause_reason = None

    def record_oauth_error(self, error: OAuthExpiredError) -> None:
        """Record an OAuth error occurrence."""
        self.oauth_errors.append({
            "message": str(error),
            "status_code": error.status_code,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        self.error_count += 1

    def to_dict(self) -> dict[str, Any]:
        """Convert session state to a dictionary for persistence."""
        return {
            "session_id": self.session_id,
            "spec_dir": str(self.spec_dir),
            "agent_type": self.agent_type,
            "started_at": self.started_at.isoformat(),
            "paused_at": self.paused_at.isoformat() if self.paused_at else None,
            "is_paused": self.is_paused,
            "pause_reason": self.pause_reason,
            "last_subtask_id": self.last_subtask_id,
            "completed_subtasks": self.completed_subtasks,
            "error_count": self.error_count,
            "oauth_errors": self.oauth_errors,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SessionState:
        """Create session state from a dictionary."""
        state = cls(
            session_id=data["session_id"],
            spec_dir=Path(data["spec_dir"]),
            agent_type=data["agent_type"],
        )
        if data.get("started_at"):
            state.started_at = datetime.fromisoformat(data["started_at"])
        if data.get("paused_at"):
            state.paused_at = datetime.fromisoformat(data["paused_at"])
        state.is_paused = data.get("is_paused", False)
        state.pause_reason = data.get("pause_reason")
        state.last_subtask_id = data.get("last_subtask_id")
        state.completed_subtasks = data.get("completed_subtasks", [])
        state.error_count = data.get("error_count", 0)
        state.oauth_errors = data.get("oauth_errors", [])
        return state


class AgentSession:
    """Manages an agent session with OAuth error handling.

    This class wraps agent execution and provides:
    - OAuth 401 error detection and graceful handling
    - Session state persistence for resumption
    - Error tracking and reporting

    Example:
        >>> session = AgentSession(
        ...     spec_dir=Path(".auto-claude/specs/001-task/"),
        ...     agent_type="coder",
        ... )
        >>> try:
        ...     result = await session.run()
        ... except OAuthExpiredError:
        ...     session.save_state()  # Save for later resumption
        ...     raise
    """

    def __init__(
        self,
        spec_dir: Path | str,
        agent_type: str = "coder",
        session_id: str | None = None,
    ):
        """Initialize an agent session.

        Args:
            spec_dir: Path to the spec directory
            agent_type: Type of agent to run (coder, reviewer, etc.)
            session_id: Optional session ID for resumption
        """
        if isinstance(spec_dir, str):
            spec_dir = Path(spec_dir)

        self.spec_dir = spec_dir
        self.agent_type = agent_type
        self.session_id = session_id or self._generate_session_id()
        self.state = SessionState(
            session_id=self.session_id,
            spec_dir=spec_dir,
            agent_type=agent_type,
        )
        self._execute_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None

    def _generate_session_id(self) -> str:
        """Generate a unique session ID."""
        import uuid
        return f"session-{uuid.uuid4().hex[:8]}"

    def set_execute_fn(
        self,
        execute_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]],
    ) -> None:
        """Set a custom execution function for testing or customization.

        Args:
            execute_fn: Custom function to execute agent tasks
        """
        self._execute_fn = execute_fn

    async def run(self) -> dict[str, Any]:
        """Run the agent session with OAuth error handling.

        This is the main entry point for session execution. It wraps
        the agent execution and catches OAuth errors to pause gracefully.

        Returns:
            A dict with session results

        Raises:
            OAuthExpiredError: When a 401 error is detected
        """
        return await run_agent_session(
            spec_dir=self.spec_dir,
            agent_type=self.agent_type,
            session_state=self.state,
            execute_fn=self._execute_fn,
        )

    def save_state(self) -> Path:
        """Save session state to disk for later resumption.

        Returns:
            Path to the saved state file
        """
        state_file = self.spec_dir / f".session-{self.session_id}.json"
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(self.state.to_dict(), f, indent=2)
        return state_file

    @classmethod
    def load_state(cls, state_file: Path) -> AgentSession:
        """Load a session from a saved state file.

        Args:
            state_file: Path to the saved state file

        Returns:
            An AgentSession instance with restored state
        """
        with open(state_file, encoding="utf-8") as f:
            data = json.load(f)

        session = cls(
            spec_dir=Path(data["spec_dir"]),
            agent_type=data["agent_type"],
            session_id=data["session_id"],
        )
        session.state = SessionState.from_dict(data)
        return session


def _check_response_for_oauth_error(
    response: dict[str, Any] | None,
    status_code: int | None = None,
) -> None:
    """Check a response for OAuth errors and raise if found.

    Args:
        response: API response dict that may contain error info
        status_code: HTTP status code if available

    Raises:
        OAuthExpiredError: If the response indicates an OAuth error
    """
    # Check explicit status code
    if status_code is not None and is_oauth_error(status_code):
        raise create_oauth_error_from_response(
            status_code=status_code,
            response_body=response,
        )

    # Check for error in response body
    if response is None:
        return

    # Check for status_code in response
    resp_status = response.get("status_code") or response.get("statusCode")
    if resp_status is not None and is_oauth_error(int(resp_status)):
        raise create_oauth_error_from_response(
            status_code=int(resp_status),
            response_body=response,
        )

    # Check for error type indicating auth failure
    error_type = response.get("error", {}).get("type", "")
    if error_type in ("authentication_error", "invalid_api_key", "token_expired"):
        raise OAuthExpiredError(
            message=response.get("error", {}).get(
                "message",
                "Authentication failed. Please run /login to re-authenticate."
            ),
            status_code=401,
        )


def _wrap_execution_with_oauth_handling(
    execute_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]],
    session_state: SessionState,
) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
    """Wrap an execution function with OAuth error handling.

    Args:
        execute_fn: The original execution function
        session_state: Session state for tracking errors

    Returns:
        A wrapped function that catches 401 errors
    """
    async def wrapped(task: dict[str, Any]) -> dict[str, Any]:
        try:
            result = await execute_fn(task)

            # Check the result for OAuth errors
            _check_response_for_oauth_error(result)

            return result

        except OAuthExpiredError:
            # Re-raise OAuth errors to be handled by the session
            raise

        except Exception as e:
            # Check if this is an HTTP error with a 401 status
            status_code = getattr(e, "status_code", None)
            if status_code is None:
                status_code = getattr(e, "status", None)

            if status_code is not None and is_oauth_error(int(status_code)):
                oauth_error = create_oauth_error_from_response(
                    status_code=int(status_code),
                    response_body=str(e),
                    original_error=e,
                )
                session_state.record_oauth_error(oauth_error)
                raise oauth_error from e

            # Check error message for 401 indicators
            error_str = str(e).lower()
            if "401" in error_str or "unauthorized" in error_str:
                oauth_error = OAuthExpiredError(
                    message=f"Authentication failed: {e}. Please run /login to re-authenticate.",
                    status_code=401,
                    original_error=e,
                )
                session_state.record_oauth_error(oauth_error)
                raise oauth_error from e

            # Re-raise other exceptions
            raise

    return wrapped


async def run_agent_session(
    spec_dir: Path | str,
    agent_type: str = "coder",
    *,
    session_state: SessionState | None = None,
    execute_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None,
    on_oauth_error: Callable[[OAuthExpiredError, SessionState], Awaitable[None]] | None = None,
    on_pause: Callable[[SessionState], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    """Run an agent session with OAuth 401 error handling.

    This function wraps agent execution and catches 401 errors,
    raising OAuthExpiredError to allow the workflow to pause
    gracefully and prompt the user to re-authenticate.

    Args:
        spec_dir: Path to the spec directory containing:
            - task_metadata.json (with task settings)
            - implementation_plan.json (with subtasks to execute)
        agent_type: Type of agent to run (coder, reviewer, etc.)
        session_state: Optional existing session state for resumption
        execute_fn: Optional custom execution function for testing.
            If not provided, uses the default agent execution logic.
        on_oauth_error: Optional callback called when OAuth error is detected.
            Receives the error and session state.
        on_pause: Optional callback called when session is paused.
            Receives the session state.

    Returns:
        A dict with session results:
            - success: Whether the session completed successfully
            - session_id: The session identifier
            - completed_subtasks: List of completed subtask IDs
            - paused: Whether the session was paused
            - pause_reason: Why the session was paused (if applicable)
            - message: Human-readable summary message

    Raises:
        OAuthExpiredError: When a 401 error is detected and workflow
            should pause for re-authentication

    Example:
        >>> try:
        ...     result = await run_agent_session(
        ...         spec_dir=Path(".auto-claude/specs/001-task/"),
        ...         agent_type="coder",
        ...     )
        ...     print(f"Completed: {result['completed_subtasks']}")
        ... except OAuthExpiredError as e:
        ...     print(f"Session paused: {e}")
        ...     print("Please run /login to re-authenticate")

    OAuth Error Handling:
        The session catches the following as OAuth errors:
        - HTTP 401 Unauthorized responses
        - Responses with error.type = "authentication_error"
        - Responses with error.type = "invalid_api_key"
        - Responses with error.type = "token_expired"
        - Exceptions with status_code = 401
        - Exceptions containing "401" or "unauthorized" in message
    """
    # Normalize spec_dir to Path
    if isinstance(spec_dir, str):
        spec_dir = Path(spec_dir)

    # Initialize or use existing session state
    if session_state is None:
        import uuid
        session_id = f"session-{uuid.uuid4().hex[:8]}"
        session_state = SessionState(
            session_id=session_id,
            spec_dir=spec_dir,
            agent_type=agent_type,
        )

    # If session was paused, mark as resumed
    if session_state.is_paused:
        session_state.resume()

    # Default execution function - placeholder for actual agent execution
    if execute_fn is None:
        async def default_execute(task: dict[str, Any]) -> dict[str, Any]:
            """Default placeholder execution function."""
            return {
                "success": True,
                "task_id": task.get("id", "unknown"),
                "message": "Task executed successfully",
            }
        execute_fn = default_execute

    # Wrap execution function with OAuth error handling
    wrapped_execute = _wrap_execution_with_oauth_handling(execute_fn, session_state)

    try:
        # Read implementation plan to get subtasks
        plan_path = spec_dir / "implementation_plan.json"
        subtasks: list[dict[str, Any]] = []

        if plan_path.exists():
            try:
                with open(plan_path, encoding="utf-8") as f:
                    plan = json.load(f)
                for phase in plan.get("phases", []):
                    subtasks.extend(phase.get("subtasks", []))
            except (json.JSONDecodeError, OSError):
                pass

        # Execute pending subtasks
        for subtask in subtasks:
            subtask_id = subtask.get("id", "unknown")
            status = subtask.get("status", "pending")

            # Skip completed subtasks
            if status == "completed":
                if subtask_id not in session_state.completed_subtasks:
                    session_state.completed_subtasks.append(subtask_id)
                continue

            # Skip if already completed in this session
            if subtask_id in session_state.completed_subtasks:
                continue

            # Track current subtask
            session_state.last_subtask_id = subtask_id

            try:
                # Execute the subtask with OAuth error handling
                result = await wrapped_execute(subtask)

                if result.get("success", True):
                    session_state.completed_subtasks.append(subtask_id)

            except OAuthExpiredError as oauth_error:
                # Pause the session due to OAuth error
                session_state.pause(
                    f"OAuth authentication failed: {oauth_error.message}"
                )
                session_state.record_oauth_error(oauth_error)

                # Call OAuth error callback if provided
                if on_oauth_error is not None:
                    await on_oauth_error(oauth_error, session_state)

                # Call pause callback if provided
                if on_pause is not None:
                    await on_pause(session_state)

                # Re-raise to signal the caller
                raise

        # Session completed successfully
        return {
            "success": True,
            "session_id": session_state.session_id,
            "completed_subtasks": session_state.completed_subtasks,
            "paused": False,
            "pause_reason": None,
            "message": f"Session completed: {len(session_state.completed_subtasks)} subtasks executed",
        }

    except OAuthExpiredError:
        # Return paused state info along with the exception
        # The exception is still raised for the caller to handle
        raise


async def resume_agent_session(
    state_file: Path,
    execute_fn: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Resume a paused agent session.

    Loads a previously saved session state and continues execution
    from where it left off.

    Args:
        state_file: Path to the saved session state file
        execute_fn: Optional custom execution function

    Returns:
        Session result dict (same as run_agent_session)

    Raises:
        OAuthExpiredError: If OAuth error occurs during resumed execution
        FileNotFoundError: If state file doesn't exist
    """
    session = AgentSession.load_state(state_file)
    if execute_fn is not None:
        session.set_execute_fn(execute_fn)
    return await session.run()


def get_session_state_file(spec_dir: Path | str, session_id: str) -> Path:
    """Get the path to a session state file.

    Args:
        spec_dir: Path to the spec directory
        session_id: The session ID

    Returns:
        Path to the session state file
    """
    if isinstance(spec_dir, str):
        spec_dir = Path(spec_dir)
    return spec_dir / f".session-{session_id}.json"


def list_paused_sessions(spec_dir: Path | str) -> list[dict[str, Any]]:
    """List all paused sessions for a spec directory.

    Args:
        spec_dir: Path to the spec directory

    Returns:
        List of paused session state dicts
    """
    if isinstance(spec_dir, str):
        spec_dir = Path(spec_dir)

    paused_sessions: list[dict[str, Any]] = []

    for state_file in spec_dir.glob(".session-*.json"):
        try:
            with open(state_file, encoding="utf-8") as f:
                data = json.load(f)
            if data.get("is_paused", False):
                paused_sessions.append(data)
        except (json.JSONDecodeError, OSError):
            continue

    return paused_sessions


# Export key classes and functions
__all__ = [
    "AgentSession",
    "SessionState",
    "run_agent_session",
    "resume_agent_session",
    "get_session_state_file",
    "list_paused_sessions",
    "OAuthExpiredError",
]
