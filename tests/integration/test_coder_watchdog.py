#!/usr/bin/env python3
"""
Integration Tests for Watchdog ↔ Coder.py
==========================================

Tests the integration between ProcessWatchdog and coder.py agent loop:
- State saved at subtask boundaries
- Recovery detected on restart
- Phase transitions checkpoint correctly
- Watchdog state persists across agent sessions
"""

import json
from pathlib import Path

import pytest

from services.process_watchdog import (
    ErrorState,
    Phase,
    ProcessState,
    ProcessWatchdog,
    RecoveryAction,
    RecoveryScenario,
)


@pytest.fixture
def test_spec_dir(tmp_path):
    """Create a temporary spec directory for testing."""
    spec_dir = tmp_path / "specs" / "001-test-feature"
    spec_dir.mkdir(parents=True)
    return spec_dir


@pytest.fixture
def test_project_dir(tmp_path):
    """Create a temporary project directory for testing."""
    project_dir = tmp_path / "project"
    project_dir.mkdir(parents=True)
    return project_dir


@pytest.fixture
def watchdog(test_spec_dir, test_project_dir):
    """Create a ProcessWatchdog instance for testing."""
    return ProcessWatchdog(test_spec_dir, test_project_dir)


class TestWatchdogCoderIntegration:
    """Tests for ProcessWatchdog integration with coder.py main loop."""

    def test_watchdog_initializes_memory_directory(self, watchdog, test_spec_dir):
        """Watchdog creates memory directory on initialization."""
        memory_dir = test_spec_dir / "memory"
        assert memory_dir.exists()
        assert memory_dir.is_dir()

    def test_watchdog_creates_initial_state_file(self, watchdog, test_spec_dir):
        """Watchdog creates process_state.json on initialization."""
        state_file = test_spec_dir / "memory" / "process_state.json"
        assert state_file.exists()

        # Verify initial state structure
        with open(state_file, encoding="utf-8") as f:
            state = json.load(f)

        assert state["spec_id"] == test_spec_dir.name
        assert state["phase"] is None
        assert state["current_subtask_id"] is None
        assert state["iteration"] == 0
        assert state["error_state"] is None
        assert state["completed"] is False
        assert "metadata" in state


class TestSubtaskBoundaryCheckpoints:
    """Tests for state persistence at subtask boundaries."""

    def test_saves_state_before_subtask_start(self, watchdog, test_spec_dir):
        """State saved before starting a subtask (recoverable checkpoint)."""
        # Simulate starting a subtask
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-1-1",
            iteration=1,
            completed=False,
        )

        # Verify state persisted
        state = watchdog.get_current_state()
        assert state is not None
        assert state.phase == "coding"
        assert state.current_subtask_id == "subtask-1-1"
        assert state.iteration == 1
        assert state.completed is False

    def test_saves_state_after_subtask_completion(self, watchdog, test_spec_dir):
        """State saved after subtask completes successfully."""
        # Simulate completing a subtask
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-1-1",
            iteration=1,
            completed=True,
        )

        # Verify state persisted with completed flag
        state = watchdog.get_current_state()
        assert state is not None
        assert state.current_subtask_id == "subtask-1-1"
        assert state.completed is True

    def test_state_persists_across_multiple_subtasks(self, watchdog, test_spec_dir):
        """State updates as subtasks progress."""
        # First subtask
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-1-1", iteration=1, completed=True
        )

        state1 = watchdog.get_current_state()
        assert state1.current_subtask_id == "subtask-1-1"

        # Second subtask
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-1-2", iteration=2, completed=False
        )

        state2 = watchdog.get_current_state()
        assert state2.current_subtask_id == "subtask-1-2"
        assert state2.iteration == 2

    def test_error_state_saved_on_subtask_failure(self, watchdog, test_spec_dir):
        """Error state persisted when subtask fails."""
        error = ErrorState(
            error_type="RuntimeError",
            message="Test failure in subtask",
            timestamp="2026-01-24T12:00:00Z",
            subtask_id="subtask-1-1",
        )

        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-1-1",
            iteration=1,
            error_state=error,
            completed=False,
        )

        state = watchdog.get_current_state()
        assert state.error_state is not None
        assert state.error_state["error_type"] == "RuntimeError"
        assert state.error_state["message"] == "Test failure in subtask"
        assert state.error_state["subtask_id"] == "subtask-1-1"


class TestPhaseTransitionCheckpoints:
    """Tests for state persistence at phase transitions."""

    def test_saves_state_during_planning_phase(self, watchdog, test_spec_dir):
        """State saved during planning phase."""
        watchdog.save_process_state(
            phase="planning",
            current_subtask_id=None,
            iteration=1,
            completed=False,
        )

        state = watchdog.get_current_state()
        assert state.phase == Phase.PLANNING.value
        assert state.current_subtask_id is None

    def test_saves_state_at_planning_to_coding_transition(self, watchdog, test_spec_dir):
        """State saved when transitioning from planning → coding."""
        # Complete planning
        watchdog.save_process_state(
            phase="planning",
            current_subtask_id=None,
            iteration=1,
            completed=True,
        )

        # Transition to coding
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id=None,
            iteration=2,
            completed=False,
        )

        state = watchdog.get_current_state()
        assert state.phase == Phase.CODING.value
        assert state.iteration == 2

    def test_saves_state_at_coding_to_qa_transition(self, watchdog, test_spec_dir):
        """State saved when transitioning from coding → QA."""
        # Complete coding
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-5-3",
            iteration=20,
            completed=True,
        )

        # Transition to QA
        watchdog.save_process_state(
            phase="qa",
            current_subtask_id=None,
            iteration=21,
            completed=False,
        )

        state = watchdog.get_current_state()
        assert state.phase == Phase.QA.value
        assert state.iteration == 21

    def test_marks_completed_when_build_finishes(self, watchdog, test_spec_dir):
        """State marked as complete when build finishes successfully."""
        watchdog.save_process_state(
            phase="qa",
            current_subtask_id=None,
            iteration=25,
            completed=True,
        )

        watchdog.mark_completed()

        state = watchdog.get_current_state()
        assert state.phase == Phase.COMPLETE.value
        assert state.completed is True


class TestRecoveryDetection:
    """Tests for recovery detection on restart."""

    def test_detects_no_recovery_needed_on_fresh_start(self, watchdog):
        """No recovery needed for fresh start (no previous state)."""
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.NO_RECOVERY_NEEDED
        assert recovery.action == "proceed"

    def test_detects_crashed_planning_scenario(self, watchdog):
        """Detects crash during planning phase."""
        # Simulate crash during planning (not completed)
        watchdog.save_process_state(
            phase="planning",
            current_subtask_id=None,
            iteration=1,
            completed=False,
        )

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.CRASHED_PLANNING
        assert recovery.action == "resume"
        assert recovery.resume_from == "planning"
        assert "planning" in recovery.message.lower()

    def test_detects_crashed_coding_scenario(self, watchdog):
        """Detects crash during coding phase."""
        # Simulate crash during coding
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-2-3",
            iteration=5,
            completed=False,
        )

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.CRASHED_CODING
        assert recovery.action == "resume"
        assert recovery.resume_from == "subtask-2-3"
        assert "coding" in recovery.message.lower()
        assert "subtask-2-3" in recovery.message

    def test_detects_crashed_review_pending_scenario(self, watchdog):
        """Detects crash while waiting for human review."""
        # Simulate crash during review
        watchdog.save_process_state(
            phase="review_pending",
            current_subtask_id=None,
            iteration=10,
            completed=False,
        )

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.CRASHED_REVIEW_PENDING
        assert recovery.action == "re-trigger-review"
        assert recovery.resume_from == "review"
        assert "review" in recovery.message.lower()

    def test_detects_crashed_qa_scenario(self, watchdog):
        """Detects crash during QA phase."""
        # Simulate crash during QA
        watchdog.save_process_state(
            phase="qa",
            current_subtask_id=None,
            iteration=15,
            completed=False,
        )

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.CRASHED_QA
        assert recovery.action == "resume"
        assert recovery.resume_from == "qa"
        assert "qa" in recovery.message.lower()

    def test_detects_oauth_expired_error(self, watchdog):
        """Detects OAuth expiration from error state."""
        error = ErrorState(
            error_type="OAuthExpiredError",
            message="OAuth token expired",
            timestamp="2026-01-24T12:00:00Z",
        )

        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-3-1",
            iteration=8,
            error_state=error,
            completed=False,
        )

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.OAUTH_EXPIRED
        assert recovery.action == "prompt-auth"
        assert "oauth" in recovery.message.lower() or "auth" in recovery.message.lower()

    def test_detects_context_exhausted_error(self, watchdog):
        """Detects context exhaustion from error state."""
        error = ErrorState(
            error_type="ContextExhaustedError",
            message="Token limit exceeded",
            timestamp="2026-01-24T12:00:00Z",
        )

        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-4-2",
            iteration=12,
            error_state=error,
            completed=False,
        )

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.CONTEXT_EXHAUSTED
        assert recovery.action == "resume"
        assert "context" in recovery.message.lower()

    def test_detects_unhandled_exception(self, watchdog):
        """Detects unhandled exception from error state."""
        error = ErrorState(
            error_type="UnknownError",
            message="Something unexpected happened",
            timestamp="2026-01-24T12:00:00Z",
        )

        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-1-1",
            iteration=2,
            error_state=error,
            completed=False,
        )

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.UNHANDLED_EXCEPTION
        assert recovery.action == "retry"
        assert "error" in recovery.message.lower()

    def test_no_recovery_for_completed_task(self, watchdog):
        """No recovery needed if task already completed."""
        # Mark as complete
        watchdog.save_process_state(
            phase="complete",
            current_subtask_id=None,
            iteration=30,
            completed=True,
        )

        watchdog.mark_completed()

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.NO_RECOVERY_NEEDED
        assert recovery.action == "proceed"


class TestCoderLoopIntegration:
    """Tests simulating coder.py agent loop integration patterns."""

    def test_agent_loop_pattern_happy_path(self, watchdog):
        """Simulates normal agent loop with state persistence."""
        # Start planning
        watchdog.save_process_state(phase="planning", iteration=1, completed=False)

        # Complete planning
        watchdog.save_process_state(phase="planning", iteration=1, completed=True)

        # Transition to coding
        watchdog.save_process_state(phase="coding", iteration=2, completed=False)

        # Process subtasks
        for i in range(1, 4):
            subtask_id = f"subtask-1-{i}"

            # Start subtask
            watchdog.save_process_state(
                phase="coding",
                current_subtask_id=subtask_id,
                iteration=2 + i,
                completed=False,
            )

            # Complete subtask
            watchdog.save_process_state(
                phase="coding",
                current_subtask_id=subtask_id,
                iteration=2 + i,
                completed=True,
            )

        # Transition to QA
        watchdog.save_process_state(phase="qa", iteration=6, completed=False)

        # Complete QA
        watchdog.save_process_state(phase="qa", iteration=6, completed=True)

        # Mark complete
        watchdog.mark_completed()

        # Verify final state
        state = watchdog.get_current_state()
        assert state.phase == Phase.COMPLETE.value
        assert state.completed is True

    def test_agent_loop_pattern_with_crash_recovery(self, watchdog):
        """Simulates agent crash and recovery in coding phase."""
        # Start coding phase
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-2-1",
            iteration=5,
            completed=False,
        )

        # Simulate crash (state persisted, but process killed)

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.CRASHED_CODING
        assert recovery.action == "resume"
        assert recovery.resume_from == "subtask-2-1"

        # Resume from checkpoint
        state = watchdog.get_current_state()
        assert state.current_subtask_id == "subtask-2-1"
        assert state.iteration == 5

        # Continue processing
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-2-1",
            iteration=6,
            completed=True,
        )

        # Verify recovery successful
        state = watchdog.get_current_state()
        assert state.completed is True

    def test_agent_loop_pattern_with_error_recovery(self, watchdog):
        """Simulates error handling and recovery."""
        # Subtask encounters error
        error = ErrorState(
            error_type="ValidationError",
            message="File validation failed",
            timestamp="2026-01-24T12:00:00Z",
            subtask_id="subtask-3-2",
        )

        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-3-2",
            iteration=8,
            error_state=error,
            completed=False,
        )

        # Restart and detect recovery
        recovery = watchdog.detect_and_recover()

        assert recovery.scenario == RecoveryScenario.UNHANDLED_EXCEPTION
        assert recovery.action == "retry"

        # Agent retries subtask (clears error state)
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-3-2",
            iteration=9,
            completed=True,
        )

        # Verify error cleared and subtask completed
        state = watchdog.get_current_state()
        assert state.error_state is None
        assert state.completed is True


class TestWatchdogStateIntegrity:
    """Tests for state file integrity across agent sessions."""

    def test_state_survives_multiple_save_calls(self, watchdog):
        """State remains consistent across multiple saves."""
        # Rapidly save state multiple times
        for i in range(10):
            watchdog.save_process_state(
                phase="coding",
                current_subtask_id=f"subtask-{i}",
                iteration=i + 1,
                completed=False,
            )

        # Verify last state persisted correctly
        state = watchdog.get_current_state()
        assert state.current_subtask_id == "subtask-9"
        assert state.iteration == 10

    def test_state_file_is_valid_json(self, watchdog, test_spec_dir):
        """State file is always valid JSON (atomic writes)."""
        # Save initial state
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-1-1",
            iteration=1,
            completed=False,
        )

        # Verify file is valid JSON
        state_file = test_spec_dir / "memory" / "process_state.json"
        with open(state_file, encoding="utf-8") as f:
            state = json.load(f)  # Should not raise JSONDecodeError

        assert state["current_subtask_id"] == "subtask-1-1"

    def test_metadata_timestamps_update(self, watchdog, test_spec_dir):
        """Metadata timestamps update on each save."""
        # First save
        watchdog.save_process_state(phase="coding", iteration=1, completed=False)

        state_file = test_spec_dir / "memory" / "process_state.json"
        with open(state_file, encoding="utf-8") as f:
            state1 = json.load(f)

        # Second save
        watchdog.save_process_state(phase="coding", iteration=2, completed=False)

        with open(state_file, encoding="utf-8") as f:
            state2 = json.load(f)

        # Verify last_updated timestamp changed
        assert state1["metadata"]["last_updated"] != state2["metadata"]["last_updated"]

    def test_clear_state_resets_to_initial(self, watchdog, test_spec_dir):
        """clear_state() resets state to initial empty state."""
        # Save some state
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-1-1",
            iteration=5,
            completed=False,
        )

        # Clear state
        watchdog.clear_state()

        # Verify reset
        state = watchdog.get_current_state()
        assert state is None  # No active state

        # Verify file still exists but is empty
        state_file = test_spec_dir / "memory" / "process_state.json"
        with open(state_file, encoding="utf-8") as f:
            data = json.load(f)

        assert data["phase"] is None
        assert data["current_subtask_id"] is None
        assert data["iteration"] == 0
