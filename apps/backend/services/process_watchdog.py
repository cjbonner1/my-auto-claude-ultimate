"""
Process Watchdog Service
========================

Automatic process state persistence and recovery from crashes and failures.
Enables autonomous tasks to survive crashes, OAuth expiration, and context exhaustion.

Key Features:
- State persistence at phase transitions and subtask boundaries
- Automatic crash detection and recovery
- 7 recovery scenarios supported (planning, coding, QA, review, OAuth, context, errors)
- Atomic file writes for data integrity
- Clean resume from last known good state

State File: {spec_dir}/memory/process_state.json
"""

import json
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


class Phase(Enum):
    """Build phases tracked by the watchdog."""

    PLANNING = "planning"
    CODING = "coding"
    QA = "qa"
    REVIEW_PENDING = "review_pending"
    COMPLETE = "complete"


class RecoveryScenario(Enum):
    """Types of recovery scenarios the watchdog can detect."""

    CRASHED_PLANNING = "crashed_planning"
    CRASHED_CODING = "crashed_coding"
    CRASHED_REVIEW_PENDING = "crashed_review_pending"
    CRASHED_QA = "crashed_qa"
    OAUTH_EXPIRED = "oauth_expired"
    CONTEXT_EXHAUSTED = "context_exhausted"
    UNHANDLED_EXCEPTION = "unhandled_exception"
    NO_RECOVERY_NEEDED = "no_recovery_needed"


@dataclass
class ErrorState:
    """Error information stored in process state."""

    error_type: str
    message: str
    timestamp: str
    subtask_id: Optional[str] = None


@dataclass
class ProcessState:
    """Current process state snapshot."""

    spec_id: str
    phase: str
    current_subtask_id: Optional[str]
    iteration: int
    timestamp: str
    error_state: Optional[dict] = None
    completed: bool = False


@dataclass
class RecoveryAction:
    """Action to take in response to detected incomplete state."""

    scenario: RecoveryScenario
    action: str  # "resume", "retry", "re-trigger-review", "prompt-auth", "escalate"
    message: str
    resume_from: Optional[str] = None  # Phase or subtask to resume from


class ProcessWatchdog:
    """
    Manages process state persistence and recovery.

    Responsibilities:
    - Save process state at phase transitions and subtask boundaries
    - Detect incomplete state on startup (crashed/failed processes)
    - Determine appropriate recovery action for each scenario
    - Maintain state integrity with atomic writes
    - Handle edge cases (corruption, missing files, concurrent access)
    """

    def __init__(self, spec_dir: Path, project_dir: Path):
        """
        Initialize process watchdog.

        Args:
            spec_dir: Spec directory for storing state
            project_dir: Root project directory
        """
        self.spec_dir = spec_dir
        self.project_dir = project_dir
        self.memory_dir = spec_dir / "memory"
        self.state_file = self.memory_dir / "process_state.json"

        # Ensure memory directory exists
        self.memory_dir.mkdir(parents=True, exist_ok=True)

        # Initialize state file if it doesn't exist
        if not self.state_file.exists():
            self._init_state()

    def _init_state(self) -> None:
        """Initialize the process state file with empty state."""
        initial_state = {
            "spec_id": self.spec_dir.name,
            "phase": None,
            "current_subtask_id": None,
            "iteration": 0,
            "timestamp": datetime.now().isoformat(),
            "error_state": None,
            "completed": False,
            "metadata": {
                "created_at": datetime.now().isoformat(),
                "last_updated": datetime.now().isoformat(),
            },
        }
        self._write_state_atomic(initial_state)

    def _load_state(self) -> dict:
        """
        Load process state from JSON file.

        Returns:
            State dictionary

        Note:
            Falls back to fresh state if file is corrupted or missing
        """
        try:
            with open(self.state_file, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as e:
            # Corrupted state file - log and reinitialize
            print(
                f"Warning: Process state file corrupted or missing ({e}). "
                "Reinitializing..."
            )
            self._init_state()
            with open(self.state_file, encoding="utf-8") as f:
                return json.load(f)

    def _write_state_atomic(self, state: dict) -> None:
        """
        Write state to file atomically (temp → replace).

        Args:
            state: State dictionary to write

        Note:
            Atomic write prevents corruption from crashes during write
        """
        # Update metadata
        if "metadata" not in state:
            state["metadata"] = {}
        state["metadata"]["last_updated"] = datetime.now().isoformat()

        # Write to temp file first
        temp_file = self.state_file.with_suffix(".tmp")
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)

        # Atomic replace (POSIX systems guarantee atomicity)
        temp_file.replace(self.state_file)

    def save_process_state(
        self,
        phase: str,
        current_subtask_id: Optional[str] = None,
        iteration: int = 1,
        error_state: Optional[ErrorState] = None,
        completed: bool = False,
    ) -> None:
        """
        Save current process state to disk.

        Call this at:
        - Phase transitions (planning → coding → qa)
        - After each subtask completion
        - Before risky operations
        - When errors occur

        Args:
            phase: Current phase (planning, coding, qa, review_pending, complete)
            current_subtask_id: ID of current subtask being worked on
            iteration: Iteration number (for retry tracking)
            error_state: Error information if saving due to failure
            completed: Whether this phase/subtask is complete

        Example:
            watchdog.save_process_state(
                phase="coding",
                current_subtask_id="subtask-1-1",
                iteration=1,
                completed=True
            )
        """
        state = {
            "spec_id": self.spec_dir.name,
            "phase": phase,
            "current_subtask_id": current_subtask_id,
            "iteration": iteration,
            "timestamp": datetime.now().isoformat(),
            "error_state": (
                {
                    "error_type": error_state.error_type,
                    "message": error_state.message,
                    "timestamp": error_state.timestamp,
                    "subtask_id": error_state.subtask_id,
                }
                if error_state
                else None
            ),
            "completed": completed,
        }

        # Load existing state to preserve metadata
        try:
            existing = self._load_state()
            if "metadata" in existing:
                state["metadata"] = existing["metadata"]
        except Exception:
            # If load fails, metadata will be created in _write_state_atomic
            pass

        self._write_state_atomic(state)

    def detect_and_recover(self) -> RecoveryAction:
        """
        Detect incomplete state and determine recovery action.

        Call this at task startup before beginning any work.

        Returns:
            RecoveryAction with scenario, action, message, and resume point

        Recovery Scenarios:
        1. Crashed during planning → Resume planning from checkpoint
        2. Crashed during coding → Resume from current subtask
        3. Crashed waiting for human review → Re-trigger review UI
        4. Crashed during QA → Resume QA phase
        5. OAuth expired → Prompt auth, resume after re-auth
        6. Context exhausted → Clean resume from last completed subtask
        7. Unhandled exception → Log error, attempt recovery or escalate
        """
        state = self._load_state()

        # No state yet - first run
        if state.get("phase") is None:
            return RecoveryAction(
                scenario=RecoveryScenario.NO_RECOVERY_NEEDED,
                action="proceed",
                message="No previous state found. Starting fresh.",
            )

        # Task completed successfully - no recovery needed
        if state.get("completed"):
            return RecoveryAction(
                scenario=RecoveryScenario.NO_RECOVERY_NEEDED,
                action="proceed",
                message="Task already completed successfully.",
            )

        # Check for error state
        error_state = state.get("error_state")
        if error_state:
            error_type = error_state.get("error_type", "").lower()

            # OAuth expired
            if "oauth" in error_type or "auth" in error_type:
                return RecoveryAction(
                    scenario=RecoveryScenario.OAUTH_EXPIRED,
                    action="prompt-auth",
                    message=(
                        "OAuth token expired during previous run. "
                        "Please re-authenticate to continue."
                    ),
                    resume_from=state.get("phase"),
                )

            # Context exhausted
            if "context" in error_type or "token" in error_type:
                return RecoveryAction(
                    scenario=RecoveryScenario.CONTEXT_EXHAUSTED,
                    action="resume",
                    message=(
                        "Context exhausted during previous run. "
                        "Resuming from last completed subtask."
                    ),
                    resume_from=state.get("current_subtask_id"),
                )

            # Unhandled exception
            return RecoveryAction(
                scenario=RecoveryScenario.UNHANDLED_EXCEPTION,
                action="retry",
                message=(
                    f"Previous run failed with error: {error_state.get('message', 'Unknown')}. "
                    "Attempting recovery..."
                ),
                resume_from=state.get("phase"),
            )

        # No error state, but process didn't complete - crashed or killed
        phase = state.get("phase")
        current_subtask = state.get("current_subtask_id")

        # Crashed during planning
        if phase == Phase.PLANNING.value:
            return RecoveryAction(
                scenario=RecoveryScenario.CRASHED_PLANNING,
                action="resume",
                message="Previous run crashed during planning. Resuming planning phase.",
                resume_from="planning",
            )

        # Crashed during coding
        if phase == Phase.CODING.value:
            return RecoveryAction(
                scenario=RecoveryScenario.CRASHED_CODING,
                action="resume",
                message=(
                    f"Previous run crashed during coding. "
                    f"Resuming from subtask: {current_subtask or 'first'}"
                ),
                resume_from=current_subtask,
            )

        # Crashed waiting for human review
        if phase == Phase.REVIEW_PENDING.value:
            return RecoveryAction(
                scenario=RecoveryScenario.CRASHED_REVIEW_PENDING,
                action="re-trigger-review",
                message="Previous run crashed while waiting for human review. Re-triggering review UI.",
                resume_from="review",
            )

        # Crashed during QA
        if phase == Phase.QA.value:
            return RecoveryAction(
                scenario=RecoveryScenario.CRASHED_QA,
                action="resume",
                message="Previous run crashed during QA. Resuming QA phase.",
                resume_from="qa",
            )

        # Unknown phase or state
        return RecoveryAction(
            scenario=RecoveryScenario.UNHANDLED_EXCEPTION,
            action="escalate",
            message=(
                f"Unknown process state (phase={phase}). Manual intervention required."
            ),
            resume_from=None,
        )

    def get_current_state(self) -> Optional[ProcessState]:
        """
        Get current process state.

        Returns:
            ProcessState object or None if no state exists
        """
        state = self._load_state()
        if state.get("phase") is None:
            return None

        error_state = state.get("error_state")
        return ProcessState(
            spec_id=state["spec_id"],
            phase=state["phase"],
            current_subtask_id=state.get("current_subtask_id"),
            iteration=state.get("iteration", 1),
            timestamp=state["timestamp"],
            error_state=error_state,
            completed=state.get("completed", False),
        )

    def clear_state(self) -> None:
        """
        Clear process state (reset to initial state).

        Use when starting a fresh build or after successful completion.
        """
        self._init_state()

    def mark_completed(self) -> None:
        """
        Mark the current task as successfully completed.

        Call this when the entire build finishes successfully.
        """
        state = self._load_state()
        state["completed"] = True
        state["phase"] = Phase.COMPLETE.value
        state["timestamp"] = datetime.now().isoformat()
        self._write_state_atomic(state)
