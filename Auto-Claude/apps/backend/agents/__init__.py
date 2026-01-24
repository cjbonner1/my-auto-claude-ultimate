"""Agents module for Auto-Claude backend."""

from agents.coder import run_autonomous_agent, get_focus_mode_status, FocusModeContext
from agents.specialist_invoker import (
    invoke_specialist,
    invoke_architect,
    invoke_code_reviewer,
    invoke_security_reviewer,
    list_available_specialists,
    get_specialist_prompt,
    SpecialistType,
    SpecialistContext,
    SpecialistResult,
)
from agents.session import (
    AgentSession,
    SessionState,
    run_agent_session,
    resume_agent_session,
    get_session_state_file,
    list_paused_sessions,
)

__all__ = [
    # Coder exports
    "run_autonomous_agent",
    "get_focus_mode_status",
    "FocusModeContext",
    # Specialist invoker exports
    "invoke_specialist",
    "invoke_architect",
    "invoke_code_reviewer",
    "invoke_security_reviewer",
    "list_available_specialists",
    "get_specialist_prompt",
    "SpecialistType",
    "SpecialistContext",
    "SpecialistResult",
    # Session exports
    "AgentSession",
    "SessionState",
    "run_agent_session",
    "resume_agent_session",
    "get_session_state_file",
    "list_paused_sessions",
]
