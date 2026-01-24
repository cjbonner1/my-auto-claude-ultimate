#!/usr/bin/env python3
"""
End-to-End Tests for Crash Recovery Flow
=========================================

Tests the complete crash recovery flow including:
- Process watchdog state persistence
- Recovery scenario detection
- Integration between watchdog and recovery manager
- Full crash-and-recover cycles
- Circular fix detection in realistic scenarios
- Rollback to good commits after failures

Requirements:
    - Python 3.10+ (uses modern type hints with | union operator)
    - pytest (for test discovery and execution)

Run with:
    apps/backend/.venv/bin/pytest tests/e2e/test_crash_recovery.py -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# Add apps/backend to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "apps" / "backend"))

from services.process_watchdog import (
    ErrorState,
    Phase,
    ProcessWatchdog,
    RecoveryScenario,
)
from services.recovery import FailureType, RecoveryManager


def setup_test_environment():
    """
    Create temporary directories for testing.

    IMPORTANT: This function properly isolates git operations by clearing
    git environment variables that may be set by pre-commit hooks. Without
    this isolation, git operations could affect the parent repository when
    tests run inside a git worktree (e.g., during pre-commit validation).

    Returns:
        Tuple of (temp_dir, spec_dir, project_dir, saved_env)
    """
    temp_dir = Path(tempfile.mkdtemp())
    spec_dir = temp_dir / "spec"
    project_dir = temp_dir / "project"

    spec_dir.mkdir(parents=True)
    project_dir.mkdir(parents=True)

    # Clear git environment variables that may be set by pre-commit hooks
    # to avoid git operations affecting the parent repository
    git_vars_to_clear = [
        "GIT_DIR",
        "GIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    ]

    saved_env = {}
    for key in git_vars_to_clear:
        saved_env[key] = os.environ.pop(key, None)

    # Set GIT_CEILING_DIRECTORIES to prevent git from discovering parent .git
    saved_env["GIT_CEILING_DIRECTORIES"] = os.environ.get("GIT_CEILING_DIRECTORIES")
    os.environ["GIT_CEILING_DIRECTORIES"] = str(temp_dir)

    # Initialize git repo in project dir
    subprocess.run(
        ["git", "init"], cwd=project_dir, capture_output=True, check=True
    )
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=project_dir,
        capture_output=True,
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=project_dir,
        capture_output=True,
    )

    # Create initial commit
    test_file = project_dir / "test.txt"
    test_file.write_text("Initial content")
    subprocess.run(["git", "add", "."], cwd=project_dir, capture_output=True)
    subprocess.run(
        ["git", "commit", "-m", "Initial commit"],
        cwd=project_dir,
        capture_output=True,
    )

    # Ensure branch is named 'main' (some git configs default to 'master')
    subprocess.run(
        ["git", "branch", "-M", "main"], cwd=project_dir, capture_output=True
    )

    return temp_dir, spec_dir, project_dir, saved_env


def cleanup_test_environment(temp_dir, saved_env=None):
    """Remove temporary directories and restore environment variables."""
    shutil.rmtree(temp_dir, ignore_errors=True)

    # Restore original environment variables if provided
    if saved_env is not None:
        for key, value in saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


class TestCrashRecoveryE2E:
    """End-to-end tests for crash recovery flow."""

    def test_crash_during_coding_phase(self):
        """
        E2E: Simulate crash during coding phase and verify recovery.

        Flow:
        1. Start coding phase, work on subtask-1
        2. Save state (simulating checkpoint before crash)
        3. "Crash" (exit without marking complete)
        4. Restart and detect incomplete state
        5. Verify recovery action is correct
        """
        print("\n\nTEST: Crash During Coding Phase (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            # Initialize watchdog
            watchdog = ProcessWatchdog(spec_dir, project_dir)

            # Simulate coding phase start
            print("  → Simulating coding phase start on subtask-1")
            watchdog.save_process_state(
                phase=Phase.CODING.value,
                current_subtask_id="subtask-1",
                iteration=1,
                completed=False,
            )

            # Verify state was saved
            state_file = spec_dir / "memory" / "process_state.json"
            assert state_file.exists(), "State file not created"
            print("  ✓ State saved before crash")

            # Simulate crash (create new watchdog instance to simulate restart)
            print("  → Simulating crash and restart")
            watchdog_after_crash = ProcessWatchdog(spec_dir, project_dir)

            # Detect and recover
            recovery = watchdog_after_crash.detect_and_recover()

            # Verify recovery action
            assert (
                recovery.scenario == RecoveryScenario.CRASHED_CODING
            ), f"Wrong scenario detected: {recovery.scenario}"
            assert recovery.action == "resume", "Should resume after coding crash"
            assert recovery.resume_from == "subtask-1", "Should resume from subtask-1"
            print(f"  ✓ Recovery detected: {recovery.message}")
            print(f"  ✓ Resume from: {recovery.resume_from}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_crash_during_qa_phase(self):
        """
        E2E: Simulate crash during QA phase and verify recovery.
        """
        print("\n\nTEST: Crash During QA Phase (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            watchdog = ProcessWatchdog(spec_dir, project_dir)

            # Simulate QA phase start
            print("  → Simulating QA phase start")
            watchdog.save_process_state(
                phase=Phase.QA.value, current_subtask_id=None, iteration=1
            )

            # Simulate crash and restart
            print("  → Simulating crash and restart")
            watchdog_after_crash = ProcessWatchdog(spec_dir, project_dir)
            recovery = watchdog_after_crash.detect_and_recover()

            # Verify recovery
            assert (
                recovery.scenario == RecoveryScenario.CRASHED_QA
            ), "Should detect QA crash"
            assert recovery.action == "resume", "Should resume QA phase"
            print(f"  ✓ Recovery detected: {recovery.message}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_crash_waiting_for_review(self):
        """
        E2E: Simulate crash while waiting for human review.
        """
        print("\n\nTEST: Crash Waiting for Review (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            watchdog = ProcessWatchdog(spec_dir, project_dir)

            # Simulate review pending state
            print("  → Simulating review pending state")
            watchdog.save_process_state(
                phase=Phase.REVIEW_PENDING.value, current_subtask_id=None, iteration=1
            )

            # Simulate crash and restart
            print("  → Simulating crash and restart")
            watchdog_after_crash = ProcessWatchdog(spec_dir, project_dir)
            recovery = watchdog_after_crash.detect_and_recover()

            # Verify recovery triggers review UI again
            assert (
                recovery.scenario == RecoveryScenario.CRASHED_REVIEW_PENDING
            ), "Should detect review pending crash"
            assert (
                recovery.action == "re-trigger-review"
            ), "Should re-trigger review UI"
            print(f"  ✓ Recovery detected: {recovery.message}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_oauth_expired_recovery(self):
        """
        E2E: Simulate OAuth expiration and verify recovery prompts for auth.
        """
        print("\n\nTEST: OAuth Expiration Recovery (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            watchdog = ProcessWatchdog(spec_dir, project_dir)

            # Simulate OAuth error during coding
            print("  → Simulating OAuth expiration during coding")
            error_state = ErrorState(
                error_type="OAuthError",
                message="OAuth token expired",
                timestamp="2026-01-24T12:00:00Z",
                subtask_id="subtask-2",
            )
            watchdog.save_process_state(
                phase=Phase.CODING.value,
                current_subtask_id="subtask-2",
                iteration=1,
                error_state=error_state,
            )

            # Simulate restart after OAuth fix
            print("  → Simulating restart")
            watchdog_after_restart = ProcessWatchdog(spec_dir, project_dir)
            recovery = watchdog_after_restart.detect_and_recover()

            # Verify recovery prompts for auth
            assert (
                recovery.scenario == RecoveryScenario.OAUTH_EXPIRED
            ), "Should detect OAuth expiration"
            assert recovery.action == "prompt-auth", "Should prompt for re-auth"
            print(f"  ✓ Recovery detected: {recovery.message}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_context_exhausted_recovery(self):
        """
        E2E: Simulate context exhaustion and verify graceful resume.
        """
        print("\n\nTEST: Context Exhausted Recovery (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            watchdog = ProcessWatchdog(spec_dir, project_dir)

            # Simulate context exhaustion
            print("  → Simulating context exhaustion during subtask-3")
            error_state = ErrorState(
                error_type="ContextExhausted",
                message="Context length exceeded",
                timestamp="2026-01-24T12:00:00Z",
                subtask_id="subtask-3",
            )
            watchdog.save_process_state(
                phase=Phase.CODING.value,
                current_subtask_id="subtask-3",
                iteration=1,
                error_state=error_state,
            )

            # Simulate restart
            print("  → Simulating restart")
            watchdog_after_restart = ProcessWatchdog(spec_dir, project_dir)
            recovery = watchdog_after_restart.detect_and_recover()

            # Verify recovery resumes from last completed subtask
            assert (
                recovery.scenario == RecoveryScenario.CONTEXT_EXHAUSTED
            ), "Should detect context exhaustion"
            assert recovery.action == "resume", "Should resume from checkpoint"
            assert (
                recovery.resume_from == "subtask-3"
            ), "Should resume from subtask where context was exhausted"
            print(f"  ✓ Recovery detected: {recovery.message}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_integration_watchdog_and_recovery_manager(self):
        """
        E2E: Test integration between watchdog and recovery manager.

        Flow:
        1. Start coding phase
        2. Record failed attempt with recovery manager
        3. Crash and restart
        4. Verify both systems coordinate properly
        """
        print("\n\nTEST: Watchdog + Recovery Manager Integration (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            # Initialize both systems
            watchdog = ProcessWatchdog(spec_dir, project_dir)
            recovery_mgr = RecoveryManager(spec_dir, project_dir)

            # Simulate coding phase with failed attempt
            print("  → Starting subtask-1 (first attempt)")
            watchdog.save_process_state(
                phase=Phase.CODING.value, current_subtask_id="subtask-1", iteration=1
            )

            # Record failed attempt
            recovery_mgr.record_attempt(
                subtask_id="subtask-1",
                session=1,
                success=False,
                approach="Using async/await pattern",
                error="Import error - asyncio not found",
            )
            print("  ✓ Failed attempt recorded")

            # Simulate crash during retry
            print("  → Simulating crash during retry")
            watchdog.save_process_state(
                phase=Phase.CODING.value, current_subtask_id="subtask-1", iteration=2
            )

            # Restart and check recovery
            print("  → Simulating restart")
            watchdog_after_crash = ProcessWatchdog(spec_dir, project_dir)
            recovery_action = watchdog_after_crash.detect_and_recover()

            # Verify watchdog detects crash
            assert (
                recovery_action.scenario == RecoveryScenario.CRASHED_CODING
            ), "Watchdog should detect coding crash"
            print(f"  ✓ Watchdog recovery: {recovery_action.message}")

            # Verify recovery manager has attempt history
            attempt_count = recovery_mgr.get_attempt_count("subtask-1")
            assert attempt_count == 1, "Recovery manager should have 1 attempt"
            print(f"  ✓ Recovery manager has {attempt_count} attempt(s) on record")

            # Get recovery hints
            hints = recovery_mgr.get_recovery_hints("subtask-1")
            assert len(hints) > 0, "Should have recovery hints"
            print(f"  ✓ Recovery hints available: {len(hints)} hint(s)")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_circular_fix_detection_e2e(self):
        """
        E2E: Test circular fix detection in realistic scenario.

        Flow:
        1. Record multiple similar approaches
        2. Crash between attempts
        3. Verify circular fix is detected on restart
        4. Verify appropriate recovery action (skip/escalate)
        """
        print("\n\nTEST: Circular Fix Detection (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            watchdog = ProcessWatchdog(spec_dir, project_dir)
            recovery_mgr = RecoveryManager(spec_dir, project_dir)

            # Simulate multiple attempts with similar approaches
            print("  → Attempt 1: async/await pattern")
            recovery_mgr.record_attempt(
                subtask_id="subtask-1",
                session=1,
                success=False,
                approach="Using async await pattern",
                error="Error 1",
            )
            watchdog.save_process_state(
                phase=Phase.CODING.value, current_subtask_id="subtask-1", iteration=1
            )

            print("  → Attempt 2: async/await with different import")
            recovery_mgr.record_attempt(
                subtask_id="subtask-1",
                session=2,
                success=False,
                approach="Using async await with different import",
                error="Error 2",
            )
            watchdog.save_process_state(
                phase=Phase.CODING.value, current_subtask_id="subtask-1", iteration=2
            )

            print("  → Attempt 3: async/await again")
            recovery_mgr.record_attempt(
                subtask_id="subtask-1",
                session=3,
                success=False,
                approach="Trying async await one more time",
                error="Error 3",
            )

            # Check if circular fix is detected
            is_circular = recovery_mgr.is_circular_fix(
                "subtask-1", "Using async await pattern again"
            )
            assert is_circular, "Circular fix should be detected"
            print("  ✓ Circular fix detected after 3 similar attempts")

            # Get recovery action
            recovery_action = recovery_mgr.determine_recovery_action(
                FailureType.CIRCULAR_FIX, "subtask-1"
            )
            assert (
                recovery_action.action == "skip"
            ), "Should skip subtask due to circular fix"
            print(f"  ✓ Recovery action: {recovery_action.action}")
            print(f"  ✓ Reason: {recovery_action.reason}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_rollback_after_broken_build(self):
        """
        E2E: Test rollback to last good commit after broken build.

        Flow:
        1. Complete subtask-1 successfully, record good commit
        2. Start subtask-2, break the build
        3. Classify failure as broken build
        4. Verify rollback action is recommended
        5. Execute rollback and verify state
        """
        print("\n\nTEST: Rollback After Broken Build (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            watchdog = ProcessWatchdog(spec_dir, project_dir)
            recovery_mgr = RecoveryManager(spec_dir, project_dir)

            # Get initial commit hash (good state)
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=project_dir,
                capture_output=True,
                text=True,
            )
            good_commit = result.stdout.strip()
            print(f"  → Good commit: {good_commit[:8]}")

            # Record good commit for subtask-1
            recovery_mgr.record_good_commit(good_commit, "subtask-1")
            recovery_mgr.record_attempt(
                subtask_id="subtask-1",
                session=1,
                success=True,
                approach="Implemented feature",
                error=None,
            )
            print("  ✓ Subtask-1 completed successfully")

            # Create a bad commit (break the build)
            bad_file = project_dir / "bad.py"
            bad_file.write_text("syntax error here !!!!")
            subprocess.run(["git", "add", "."], cwd=project_dir, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "Breaking commit"],
                cwd=project_dir,
                capture_output=True,
            )
            print("  → Created breaking commit")

            # Classify failure
            failure_type = recovery_mgr.classify_failure(
                "SyntaxError: unexpected token", "subtask-2"
            )
            assert (
                failure_type == FailureType.BROKEN_BUILD
            ), "Should classify as broken build"
            print("  ✓ Failure classified as BROKEN_BUILD")

            # Determine recovery action
            recovery_action = recovery_mgr.determine_recovery_action(
                failure_type, "subtask-2"
            )
            assert (
                recovery_action.action == "rollback"
            ), "Should recommend rollback"
            assert (
                recovery_action.target == good_commit
            ), "Should target the good commit"
            print(f"  ✓ Recovery action: {recovery_action.action}")
            print(f"  ✓ Rollback target: {recovery_action.target[:8]}")

            # Execute rollback
            success = recovery_mgr.rollback_to_commit(good_commit)
            assert success, "Rollback should succeed"
            print("  ✓ Rollback executed successfully")

            # Verify we're back at good commit
            result = subprocess.run(
                ["git", "rev-parse", "HEAD"],
                cwd=project_dir,
                capture_output=True,
                text=True,
            )
            current_commit = result.stdout.strip()
            assert (
                current_commit == good_commit
            ), "Should be back at good commit after rollback"
            print(f"  ✓ Verified current commit: {current_commit[:8]}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_successful_completion_no_recovery(self):
        """
        E2E: Verify no recovery is needed after successful completion.
        """
        print("\n\nTEST: Successful Completion (No Recovery Needed)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            watchdog = ProcessWatchdog(spec_dir, project_dir)

            # Simulate successful completion
            print("  → Simulating successful task completion")
            watchdog.save_process_state(
                phase=Phase.COMPLETE.value,
                current_subtask_id=None,
                iteration=1,
                completed=True,
            )

            # Restart and check recovery
            print("  → Simulating restart")
            watchdog_after_restart = ProcessWatchdog(spec_dir, project_dir)
            recovery = watchdog_after_restart.detect_and_recover()

            # Verify no recovery needed
            assert (
                recovery.scenario == RecoveryScenario.NO_RECOVERY_NEEDED
            ), "Should not need recovery after completion"
            assert recovery.action == "proceed", "Should proceed normally"
            print(f"  ✓ Recovery check: {recovery.message}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_state_corruption_recovery(self):
        """
        E2E: Test recovery from corrupted state file.

        Flow:
        1. Create valid state
        2. Corrupt the state file
        3. Verify graceful fallback to fresh state
        """
        print("\n\nTEST: State Corruption Recovery (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            watchdog = ProcessWatchdog(spec_dir, project_dir)

            # Create valid state
            print("  → Creating valid state")
            watchdog.save_process_state(
                phase=Phase.CODING.value, current_subtask_id="subtask-1", iteration=1
            )

            # Corrupt the state file
            state_file = spec_dir / "memory" / "process_state.json"
            print("  → Corrupting state file")
            state_file.write_text("{ invalid json !!! }")

            # Try to load state (should handle corruption gracefully)
            print("  → Attempting to load corrupted state")
            watchdog_after_corruption = ProcessWatchdog(spec_dir, project_dir)
            recovery = watchdog_after_corruption.detect_and_recover()

            # Should reinitialize with fresh state
            assert (
                recovery.scenario == RecoveryScenario.NO_RECOVERY_NEEDED
            ), "Should fall back to fresh state"
            print("  ✓ Corrupted state handled gracefully")
            print(f"  ✓ Recovery: {recovery.message}")

        finally:
            cleanup_test_environment(temp_dir, saved_env)


def run_all_e2e_tests():
    """Run all E2E tests."""
    print("=" * 80)
    print("CRASH RECOVERY - END-TO-END TEST SUITE")
    print("=" * 80)

    # Create test instance
    test_suite = TestCrashRecoveryE2E()

    tests = [
        test_suite.test_crash_during_coding_phase,
        test_suite.test_crash_during_qa_phase,
        test_suite.test_crash_waiting_for_review,
        test_suite.test_oauth_expired_recovery,
        test_suite.test_context_exhausted_recovery,
        test_suite.test_integration_watchdog_and_recovery_manager,
        test_suite.test_circular_fix_detection_e2e,
        test_suite.test_rollback_after_broken_build,
        test_suite.test_successful_completion_no_recovery,
        test_suite.test_state_corruption_recovery,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except AssertionError as e:
            print(f"\n  ✗ FAILED: {e}\n")
            failed += 1
        except Exception as e:
            print(f"\n  ✗ ERROR: {e}\n")
            import traceback

            traceback.print_exc()
            failed += 1

    print("\n" + "=" * 80)
    print(f"RESULTS: {passed} passed, {failed} failed")
    print("=" * 80)

    return failed == 0


if __name__ == "__main__":
    success = run_all_e2e_tests()
    sys.exit(0 if success else 1)
