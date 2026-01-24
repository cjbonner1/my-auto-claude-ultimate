#!/usr/bin/env python3
"""
Tests for Process Watchdog Service
===================================

Tests the process_watchdog.py module functionality including:
- Process state persistence and loading
- Atomic file writes
- Recovery detection for all 7 scenarios
- State corruption handling
- Edge cases (missing directories, concurrent access, etc.)
"""

import json
import shutil
import tempfile
from datetime import datetime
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
def temp_dirs():
    """Create temporary directories for testing."""
    temp_root = Path(tempfile.mkdtemp())
    spec_dir = temp_root / "specs" / "001-test-spec"
    project_dir = temp_root / "project"

    spec_dir.mkdir(parents=True, exist_ok=True)
    project_dir.mkdir(parents=True, exist_ok=True)

    yield spec_dir, project_dir

    # Cleanup
    shutil.rmtree(temp_root, ignore_errors=True)


@pytest.fixture
def watchdog(temp_dirs):
    """Create ProcessWatchdog instance for testing."""
    spec_dir, project_dir = temp_dirs
    return ProcessWatchdog(spec_dir=spec_dir, project_dir=project_dir)


class TestWatchdogInitialization:
    """Tests for ProcessWatchdog initialization."""

    def test_init_creates_memory_directory(self, temp_dirs):
        """Initialization creates memory directory if it doesn't exist."""
        spec_dir, project_dir = temp_dirs
        memory_dir = spec_dir / "memory"

        # Ensure directory doesn't exist
        if memory_dir.exists():
            shutil.rmtree(memory_dir)

        watchdog = ProcessWatchdog(spec_dir=spec_dir, project_dir=project_dir)

        assert memory_dir.exists()
        assert memory_dir.is_dir()
        assert watchdog.memory_dir == memory_dir

    def test_init_creates_state_file(self, temp_dirs):
        """Initialization creates process_state.json if it doesn't exist."""
        spec_dir, project_dir = temp_dirs
        state_file = spec_dir / "memory" / "process_state.json"

        # Ensure file doesn't exist
        if state_file.exists():
            state_file.unlink()

        watchdog = ProcessWatchdog(spec_dir=spec_dir, project_dir=project_dir)

        assert state_file.exists()
        assert watchdog.state_file == state_file

    def test_init_state_has_correct_schema(self, watchdog):
        """Initial state file has correct schema."""
        with open(watchdog.state_file, encoding="utf-8") as f:
            state = json.load(f)

        assert "spec_id" in state
        assert "phase" in state
        assert "current_subtask_id" in state
        assert "iteration" in state
        assert "timestamp" in state
        assert "error_state" in state
        assert "completed" in state
        assert "metadata" in state

        # Initial values
        assert state["phase"] is None
        assert state["current_subtask_id"] is None
        assert state["iteration"] == 0
        assert state["error_state"] is None
        assert state["completed"] is False

    def test_init_preserves_existing_state(self, temp_dirs):
        """Initialization doesn't overwrite existing state file."""
        spec_dir, project_dir = temp_dirs

        # Create watchdog and save state
        watchdog1 = ProcessWatchdog(spec_dir=spec_dir, project_dir=project_dir)
        watchdog1.save_process_state(
            phase="coding", current_subtask_id="subtask-1", iteration=5
        )

        # Create new watchdog instance - should not overwrite
        watchdog2 = ProcessWatchdog(spec_dir=spec_dir, project_dir=project_dir)
        state = watchdog2._load_state()

        assert state["phase"] == "coding"
        assert state["current_subtask_id"] == "subtask-1"
        assert state["iteration"] == 5


class TestStatePersistence:
    """Tests for saving and loading process state."""

    def test_save_process_state_basic(self, watchdog):
        """Saves process state with basic fields."""
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-1-1", iteration=1
        )

        with open(watchdog.state_file, encoding="utf-8") as f:
            state = json.load(f)

        assert state["phase"] == "coding"
        assert state["current_subtask_id"] == "subtask-1-1"
        assert state["iteration"] == 1
        assert state["completed"] is False
        assert state["error_state"] is None

    def test_save_process_state_with_error(self, watchdog):
        """Saves process state with error information."""
        error = ErrorState(
            error_type="OAuthError",
            message="Token expired",
            timestamp=datetime.now().isoformat(),
            subtask_id="subtask-2",
        )

        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-2",
            iteration=1,
            error_state=error,
        )

        with open(watchdog.state_file, encoding="utf-8") as f:
            state = json.load(f)

        assert state["error_state"] is not None
        assert state["error_state"]["error_type"] == "OAuthError"
        assert state["error_state"]["message"] == "Token expired"
        assert state["error_state"]["subtask_id"] == "subtask-2"

    def test_save_process_state_completed(self, watchdog):
        """Saves process state with completed flag."""
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-5",
            iteration=1,
            completed=True,
        )

        with open(watchdog.state_file, encoding="utf-8") as f:
            state = json.load(f)

        assert state["completed"] is True

    def test_save_process_state_updates_timestamp(self, watchdog):
        """Each save updates the timestamp."""
        watchdog.save_process_state(phase="planning")
        with open(watchdog.state_file, encoding="utf-8") as f:
            state1 = json.load(f)
        timestamp1 = state1["timestamp"]

        # Small delay to ensure different timestamp
        import time

        time.sleep(0.01)

        watchdog.save_process_state(phase="coding")
        with open(watchdog.state_file, encoding="utf-8") as f:
            state2 = json.load(f)
        timestamp2 = state2["timestamp"]

        assert timestamp1 != timestamp2

    def test_save_preserves_metadata(self, watchdog):
        """Saving state preserves metadata.created_at."""
        # First save
        watchdog.save_process_state(phase="planning")
        with open(watchdog.state_file, encoding="utf-8") as f:
            state1 = json.load(f)
        created_at = state1["metadata"]["created_at"]

        # Second save
        watchdog.save_process_state(phase="coding")
        with open(watchdog.state_file, encoding="utf-8") as f:
            state2 = json.load(f)

        # created_at should be preserved, last_updated should change
        assert state2["metadata"]["created_at"] == created_at
        assert state2["metadata"]["last_updated"] != created_at


class TestAtomicWrites:
    """Tests for atomic file write operations."""

    def test_atomic_write_creates_temp_file(self, watchdog):
        """Atomic write uses temporary file."""
        temp_file = watchdog.state_file.with_suffix(".tmp")

        # Ensure temp file doesn't exist before
        if temp_file.exists():
            temp_file.unlink()

        state = {"test": "data"}
        watchdog._write_state_atomic(state)

        # Temp file should not exist after (replaced by actual file)
        assert not temp_file.exists()
        assert watchdog.state_file.exists()

    def test_atomic_write_json_format(self, watchdog):
        """Atomic write produces valid JSON."""
        state = {
            "spec_id": "001",
            "phase": "coding",
            "nested": {"key": "value"},
            "array": [1, 2, 3],
        }
        watchdog._write_state_atomic(state)

        with open(watchdog.state_file, encoding="utf-8") as f:
            loaded = json.load(f)

        assert loaded["spec_id"] == "001"
        assert loaded["phase"] == "coding"
        assert loaded["nested"]["key"] == "value"
        assert loaded["array"] == [1, 2, 3]

    def test_atomic_write_adds_metadata(self, watchdog):
        """Atomic write adds last_updated metadata."""
        state = {"test": "data"}
        watchdog._write_state_atomic(state)

        with open(watchdog.state_file, encoding="utf-8") as f:
            loaded = json.load(f)

        assert "metadata" in loaded
        assert "last_updated" in loaded["metadata"]


class TestStateLoading:
    """Tests for loading process state from file."""

    def test_load_state_returns_dict(self, watchdog):
        """Load state returns dictionary."""
        watchdog.save_process_state(phase="coding")
        state = watchdog._load_state()

        assert isinstance(state, dict)
        assert "phase" in state
        assert state["phase"] == "coding"

    def test_load_state_handles_corruption(self, watchdog):
        """Load state handles corrupted JSON file."""
        # Write invalid JSON
        with open(watchdog.state_file, "w", encoding="utf-8") as f:
            f.write("{ invalid json syntax }")

        # Should not crash, should reinitialize
        state = watchdog._load_state()

        assert isinstance(state, dict)
        assert state["phase"] is None  # Fresh initialization

    def test_load_state_handles_missing_file(self, watchdog):
        """Load state handles missing state file."""
        # Delete state file
        watchdog.state_file.unlink()

        # Should not crash, should reinitialize
        state = watchdog._load_state()

        assert isinstance(state, dict)
        assert state["phase"] is None


class TestRecoveryDetection:
    """Tests for detecting and recovering from incomplete states."""

    def test_no_recovery_needed_fresh_start(self, watchdog):
        """No recovery needed for fresh start."""
        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.NO_RECOVERY_NEEDED
        assert action.action == "proceed"
        assert "No previous state" in action.message

    def test_no_recovery_needed_completed_task(self, watchdog):
        """No recovery needed if task already completed."""
        watchdog.save_process_state(phase="complete", completed=True)

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.NO_RECOVERY_NEEDED
        assert action.action == "proceed"
        assert "already completed" in action.message

    def test_crashed_during_planning(self, watchdog):
        """Detects crash during planning phase."""
        watchdog.save_process_state(phase="planning", iteration=1)

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.CRASHED_PLANNING
        assert action.action == "resume"
        assert "crashed during planning" in action.message.lower()
        assert action.resume_from == "planning"

    def test_crashed_during_coding(self, watchdog):
        """Detects crash during coding phase."""
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-3", iteration=1
        )

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.CRASHED_CODING
        assert action.action == "resume"
        assert "crashed during coding" in action.message.lower()
        assert action.resume_from == "subtask-3"

    def test_crashed_review_pending(self, watchdog):
        """Detects crash while waiting for human review."""
        watchdog.save_process_state(phase="review_pending", iteration=1)

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.CRASHED_REVIEW_PENDING
        assert action.action == "re-trigger-review"
        assert "review" in action.message.lower()
        assert action.resume_from == "review"

    def test_crashed_during_qa(self, watchdog):
        """Detects crash during QA phase."""
        watchdog.save_process_state(phase="qa", iteration=1)

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.CRASHED_QA
        assert action.action == "resume"
        assert "crashed during qa" in action.message.lower()
        assert action.resume_from == "qa"

    def test_oauth_expired(self, watchdog):
        """Detects OAuth expiration."""
        error = ErrorState(
            error_type="OAuthError",
            message="Token expired",
            timestamp=datetime.now().isoformat(),
        )
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-1", error_state=error
        )

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.OAUTH_EXPIRED
        assert action.action == "prompt-auth"
        assert "oauth" in action.message.lower() or "auth" in action.message.lower()
        assert action.resume_from == "coding"

    def test_context_exhausted(self, watchdog):
        """Detects context exhaustion."""
        error = ErrorState(
            error_type="ContextError",
            message="Context limit exceeded",
            timestamp=datetime.now().isoformat(),
            subtask_id="subtask-5",
        )
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-5", error_state=error
        )

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.CONTEXT_EXHAUSTED
        assert action.action == "resume"
        assert "context" in action.message.lower()
        assert action.resume_from == "subtask-5"

    def test_unhandled_exception_with_error_state(self, watchdog):
        """Detects unhandled exception from error state."""
        error = ErrorState(
            error_type="UnknownError",
            message="Something went wrong",
            timestamp=datetime.now().isoformat(),
        )
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-2", error_state=error
        )

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.UNHANDLED_EXCEPTION
        assert action.action == "retry"
        assert "failed with error" in action.message.lower()

    def test_unknown_phase_escalates(self, watchdog):
        """Unknown phase triggers escalation."""
        # Manually write invalid phase
        state = watchdog._load_state()
        state["phase"] = "invalid_phase"
        watchdog._write_state_atomic(state)

        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.UNHANDLED_EXCEPTION
        assert action.action == "escalate"
        assert "unknown process state" in action.message.lower()
        assert action.resume_from is None


class TestGetCurrentState:
    """Tests for retrieving current process state."""

    def test_get_current_state_returns_none_fresh(self, watchdog):
        """Returns None for fresh state with no phase."""
        state = watchdog.get_current_state()

        assert state is None

    def test_get_current_state_returns_process_state(self, watchdog):
        """Returns ProcessState object with correct data."""
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-1", iteration=2
        )

        state = watchdog.get_current_state()

        assert isinstance(state, ProcessState)
        assert state.phase == "coding"
        assert state.current_subtask_id == "subtask-1"
        assert state.iteration == 2
        assert state.completed is False

    def test_get_current_state_includes_error(self, watchdog):
        """Returns error state if present."""
        error = ErrorState(
            error_type="TestError",
            message="Test message",
            timestamp=datetime.now().isoformat(),
        )
        watchdog.save_process_state(phase="coding", error_state=error)

        state = watchdog.get_current_state()

        assert state.error_state is not None
        assert state.error_state["error_type"] == "TestError"


class TestStateManagement:
    """Tests for state management operations."""

    def test_clear_state_resets_to_initial(self, watchdog):
        """Clear state resets to initial empty state."""
        # Save some state
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-5", iteration=3
        )

        # Clear state
        watchdog.clear_state()

        # Load and verify
        state = watchdog._load_state()
        assert state["phase"] is None
        assert state["current_subtask_id"] is None
        assert state["iteration"] == 0
        assert state["completed"] is False

    def test_mark_completed_sets_flags(self, watchdog):
        """Mark completed sets completed flag and phase."""
        watchdog.save_process_state(phase="coding", current_subtask_id="subtask-10")

        watchdog.mark_completed()

        state = watchdog._load_state()
        assert state["completed"] is True
        assert state["phase"] == "complete"

    def test_mark_completed_preserves_other_fields(self, watchdog):
        """Mark completed preserves other state fields."""
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-10", iteration=5
        )

        watchdog.mark_completed()

        state = watchdog._load_state()
        assert state["current_subtask_id"] == "subtask-10"
        assert state["iteration"] == 5


class TestEdgeCases:
    """Tests for edge cases and error conditions."""

    def test_concurrent_writes_dont_corrupt(self, watchdog):
        """Multiple rapid writes don't corrupt state file."""
        # Simulate rapid state updates
        for i in range(10):
            watchdog.save_process_state(
                phase="coding", current_subtask_id=f"subtask-{i}", iteration=i
            )

        # Should still be valid JSON
        state = watchdog._load_state()
        assert isinstance(state, dict)
        assert "phase" in state

    def test_handles_unicode_in_error_messages(self, watchdog):
        """Handles unicode characters in error messages."""
        error = ErrorState(
            error_type="UnicodeTest",
            message="Error with unicode: 你好 🚀",
            timestamp=datetime.now().isoformat(),
        )
        watchdog.save_process_state(phase="coding", error_state=error)

        # Should load without errors
        state = watchdog._load_state()
        assert state["error_state"]["message"] == "Error with unicode: 你好 🚀"

    def test_handles_very_long_subtask_ids(self, watchdog):
        """Handles very long subtask IDs."""
        long_id = "subtask-" + "x" * 500
        watchdog.save_process_state(phase="coding", current_subtask_id=long_id)

        state = watchdog._load_state()
        assert state["current_subtask_id"] == long_id

    def test_phase_enum_values_match_strings(self):
        """Phase enum values match expected strings."""
        assert Phase.PLANNING.value == "planning"
        assert Phase.CODING.value == "coding"
        assert Phase.QA.value == "qa"
        assert Phase.REVIEW_PENDING.value == "review_pending"
        assert Phase.COMPLETE.value == "complete"

    def test_recovery_scenario_enum_values(self):
        """Recovery scenario enum has all expected values."""
        scenarios = [
            RecoveryScenario.CRASHED_PLANNING,
            RecoveryScenario.CRASHED_CODING,
            RecoveryScenario.CRASHED_REVIEW_PENDING,
            RecoveryScenario.CRASHED_QA,
            RecoveryScenario.OAUTH_EXPIRED,
            RecoveryScenario.CONTEXT_EXHAUSTED,
            RecoveryScenario.UNHANDLED_EXCEPTION,
            RecoveryScenario.NO_RECOVERY_NEEDED,
        ]
        assert len(scenarios) == 8

    def test_state_file_path_construction(self, temp_dirs):
        """State file path constructed correctly."""
        spec_dir, project_dir = temp_dirs
        watchdog = ProcessWatchdog(spec_dir=spec_dir, project_dir=project_dir)

        expected_path = spec_dir / "memory" / "process_state.json"
        assert watchdog.state_file == expected_path

    def test_memory_directory_permissions(self, watchdog):
        """Memory directory has correct permissions."""
        memory_dir = watchdog.memory_dir

        assert memory_dir.exists()
        assert memory_dir.is_dir()
        # Directory should be readable and writable
        assert memory_dir.stat().st_mode & 0o600


class TestRecoveryActionDataclass:
    """Tests for RecoveryAction dataclass."""

    def test_recovery_action_creation(self):
        """RecoveryAction can be created with required fields."""
        action = RecoveryAction(
            scenario=RecoveryScenario.CRASHED_CODING,
            action="resume",
            message="Test message",
        )

        assert action.scenario == RecoveryScenario.CRASHED_CODING
        assert action.action == "resume"
        assert action.message == "Test message"
        assert action.resume_from is None

    def test_recovery_action_with_resume_from(self):
        """RecoveryAction supports resume_from field."""
        action = RecoveryAction(
            scenario=RecoveryScenario.CRASHED_CODING,
            action="resume",
            message="Test message",
            resume_from="subtask-5",
        )

        assert action.resume_from == "subtask-5"


class TestErrorStateDataclass:
    """Tests for ErrorState dataclass."""

    def test_error_state_creation(self):
        """ErrorState can be created with required fields."""
        timestamp = datetime.now().isoformat()
        error = ErrorState(
            error_type="TestError", message="Test message", timestamp=timestamp
        )

        assert error.error_type == "TestError"
        assert error.message == "Test message"
        assert error.timestamp == timestamp
        assert error.subtask_id is None

    def test_error_state_with_subtask_id(self):
        """ErrorState supports optional subtask_id."""
        error = ErrorState(
            error_type="TestError",
            message="Test message",
            timestamp=datetime.now().isoformat(),
            subtask_id="subtask-10",
        )

        assert error.subtask_id == "subtask-10"


class TestProcessStateDataclass:
    """Tests for ProcessState dataclass."""

    def test_process_state_creation(self):
        """ProcessState can be created with required fields."""
        timestamp = datetime.now().isoformat()
        state = ProcessState(
            spec_id="001",
            phase="coding",
            current_subtask_id="subtask-1",
            iteration=1,
            timestamp=timestamp,
        )

        assert state.spec_id == "001"
        assert state.phase == "coding"
        assert state.current_subtask_id == "subtask-1"
        assert state.iteration == 1
        assert state.timestamp == timestamp
        assert state.error_state is None
        assert state.completed is False

    def test_process_state_with_optional_fields(self):
        """ProcessState supports optional error_state and completed."""
        error_dict = {"error_type": "Test", "message": "Error"}
        state = ProcessState(
            spec_id="001",
            phase="coding",
            current_subtask_id=None,
            iteration=1,
            timestamp=datetime.now().isoformat(),
            error_state=error_dict,
            completed=True,
        )

        assert state.error_state == error_dict
        assert state.completed is True


class TestIntegrationScenarios:
    """Integration tests for complete workflows."""

    def test_full_lifecycle_planning_to_completion(self, watchdog):
        """Test full lifecycle from planning to completion."""
        # Start planning
        watchdog.save_process_state(phase="planning", iteration=1)
        assert watchdog.get_current_state().phase == "planning"

        # Move to coding
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-1", iteration=1
        )
        assert watchdog.get_current_state().current_subtask_id == "subtask-1"

        # Complete subtasks
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-2", iteration=1
        )
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-3", iteration=1, completed=True
        )

        # Move to QA
        watchdog.save_process_state(phase="qa", iteration=1)
        assert watchdog.get_current_state().phase == "qa"

        # Mark complete
        watchdog.mark_completed()
        assert watchdog.get_current_state().completed is True

    def test_crash_and_recovery_workflow(self, watchdog):
        """Test crash detection and recovery workflow."""
        # Save state mid-coding
        watchdog.save_process_state(
            phase="coding", current_subtask_id="subtask-5", iteration=1
        )

        # Simulate process restart - detect and recover
        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.CRASHED_CODING
        assert action.action == "resume"
        assert action.resume_from == "subtask-5"

        # Resume from checkpoint
        state = watchdog.get_current_state()
        assert state.current_subtask_id == "subtask-5"

    def test_error_handling_and_recovery(self, watchdog):
        """Test error state persistence and recovery."""
        # Save error state
        error = ErrorState(
            error_type="ContextError",
            message="Context exhausted",
            timestamp=datetime.now().isoformat(),
            subtask_id="subtask-8",
        )
        watchdog.save_process_state(
            phase="coding",
            current_subtask_id="subtask-8",
            iteration=2,
            error_state=error,
        )

        # Detect recovery scenario
        action = watchdog.detect_and_recover()

        assert action.scenario == RecoveryScenario.CONTEXT_EXHAUSTED
        assert action.action == "resume"
        assert "context" in action.message.lower()

        # Verify error state preserved
        state = watchdog.get_current_state()
        assert state.error_state["error_type"] == "ContextError"
