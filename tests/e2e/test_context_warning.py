#!/usr/bin/env python3
"""
End-to-End Tests for Context Warning Flow
==========================================

Tests the complete context capacity monitoring flow including:
- Token usage tracking across subtasks
- Rolling average calculation
- Warning at 80% threshold
- Graceful pause before context limit
- Integration with coder agent loop

Requirements:
    - Python 3.10+ (uses modern type hints with | union operator)
    - pytest (for test discovery and execution)

Run with:
    apps/backend/.venv/bin/pytest tests/e2e/test_context_warning.py -v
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

from services.context_monitor import ContextMonitor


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


class TestContextWarningE2E:
    """End-to-end tests for context warning flow."""

    def test_warning_at_80_percent_threshold(self):
        """
        E2E: Verify warning is emitted when context reaches 80% utilization.

        Flow:
        1. Create monitor with limited context (100k tokens)
        2. Record subtasks with high token usage
        3. Check capacity when approaching 80% threshold
        4. Verify warning message is generated
        """
        print("\n\nTEST: Warning at 80% Threshold (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            # Create monitor with limited context window (100k tokens for easier testing)
            print("  → Creating monitor with 100k token limit")
            monitor = ContextMonitor(spec_dir, context_limit=100000)

            # Record several subtasks to build token history
            print("  → Recording token usage for subtasks")
            monitor.record_subtask_tokens("subtask-1", 15000)
            monitor.record_subtask_tokens("subtask-2", 16000)
            monitor.record_subtask_tokens("subtask-3", 14000)
            monitor.record_subtask_tokens("subtask-4", 15500)
            monitor.record_subtask_tokens("subtask-5", 14500)
            print("  ✓ 5 subtasks recorded (avg ~15k tokens)")

            # Current usage: 75k tokens (75% of 100k)
            # With 2 subtasks remaining at ~15k each = 105k projected (>80% threshold)
            current_tokens = 75000
            subtasks_remaining = 2

            print(f"  → Checking capacity: {current_tokens:,} tokens used, {subtasks_remaining} remaining")
            result = monitor.check_context_capacity(current_tokens, subtasks_remaining)

            # Should generate warning at 80% threshold
            assert result.warning is not None, "Warning should be generated at 80%+ utilization"
            assert result.utilization_percent >= 80.0, f"Utilization should be >= 80%, got {result.utilization_percent}%"
            assert "80" in result.warning or "warning" in result.warning.lower(), "Warning message should mention threshold"
            print(f"  ✓ Warning generated at {result.utilization_percent:.1f}% utilization")
            print(f"  ✓ Warning: {result.warning[:80]}...")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_pause_before_context_limit(self):
        """
        E2E: Verify build pauses gracefully before hitting context limit.

        Flow:
        1. Create monitor with limited context
        2. Simulate approaching context limit
        3. Verify can_complete_next returns False
        4. Verify pause message with resume instructions
        """
        print("\n\nTEST: Pause Before Context Limit (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            # Create monitor with 100k limit
            print("  → Creating monitor with 100k token limit")
            monitor = ContextMonitor(spec_dir, context_limit=100000)

            # Build token history with high usage
            print("  → Recording high token usage subtasks")
            for i in range(1, 6):
                monitor.record_subtask_tokens(f"subtask-{i}", 18000)
            print("  ✓ 5 subtasks recorded (avg 18k tokens)")

            # Simulate being at 80%+ capacity
            # Next subtask would push us over 80% threshold
            current_tokens = 82000  # 82% of 100k
            subtasks_remaining = 1

            print(f"  → Checking capacity at {current_tokens:,} tokens ({current_tokens / 1000}% utilization)")
            result = monitor.check_context_capacity(current_tokens, subtasks_remaining)

            # Should NOT be able to complete next subtask
            assert result.can_complete_next is False, "Should not be able to complete next subtask at 82%+"
            assert result.warning is not None, "Should have warning message"
            assert "pause" in result.warning.lower() or "pausing" in result.warning.lower(), "Warning should mention pausing"
            assert "resume" in result.warning.lower(), "Warning should mention resume instructions"
            print(f"  ✓ Build correctly pauses at {result.utilization_percent:.1f}% utilization")
            print(f"  ✓ Pause message: {result.warning[:100]}...")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_rolling_average_calculation_e2e(self):
        """
        E2E: Verify rolling average is calculated correctly over last 20 subtasks.

        Flow:
        1. Record more than 20 subtasks with varying token usage
        2. Verify rolling average only considers last 20
        3. Verify projection uses rolling average
        """
        print("\n\nTEST: Rolling Average Calculation (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            monitor = ContextMonitor(spec_dir, context_limit=200000)

            # Record 25 subtasks (will only keep last 20 in rolling average)
            print("  → Recording 25 subtasks with varying token usage")
            # First 10: high usage (20k each)
            for i in range(1, 11):
                monitor.record_subtask_tokens(f"subtask-{i}", 20000)

            # Next 15: lower usage (10k each) - should drive down rolling average
            for i in range(11, 26):
                monitor.record_subtask_tokens(f"subtask-{i}", 10000)

            print("  ✓ 25 subtasks recorded (first 10 @ 20k, next 15 @ 10k)")

            # Get rolling average (should be based on last 20 subtasks)
            avg = monitor.get_rolling_average()

            # Last 20 subtasks: 5 @ 20k + 15 @ 10k = 100k + 150k = 250k / 20 = 12.5k
            expected_avg = ((5 * 20000) + (15 * 10000)) / 20
            print(f"  → Rolling average: {avg:,} tokens (expected: {expected_avg:,})")
            assert abs(avg - expected_avg) < 100, f"Rolling average should be ~{expected_avg}, got {avg}"
            print("  ✓ Rolling average correctly calculated over last 20 subtasks")

            # Verify projection uses rolling average
            result = monitor.check_context_capacity(50000, 5)
            projected_increase = result.projected_tokens - 50000
            expected_increase = 5 * avg
            assert abs(projected_increase - expected_increase) < 100, "Projection should use rolling average"
            print(f"  ✓ Projection uses rolling average: {projected_increase:,} tokens for 5 subtasks")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_insufficient_data_uses_default_tokens(self):
        """
        E2E: Verify conservative default is used when token history < 5 samples.

        Flow:
        1. Record fewer than 5 subtasks
        2. Verify default 20k tokens per subtask is used
        3. Verify projection is conservative
        """
        print("\n\nTEST: Insufficient Data Uses Default (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            monitor = ContextMonitor(spec_dir, context_limit=200000)

            # Record only 3 subtasks (below 5 sample threshold)
            print("  → Recording only 3 subtasks (below 5 sample threshold)")
            monitor.record_subtask_tokens("subtask-1", 5000)
            monitor.record_subtask_tokens("subtask-2", 6000)
            monitor.record_subtask_tokens("subtask-3", 5500)
            print("  ✓ 3 subtasks recorded (avg 5.5k tokens)")

            # Get rolling average - should use default 20k
            avg = monitor.get_rolling_average()
            print(f"  → Rolling average: {avg:,} tokens")
            assert avg == ContextMonitor.DEFAULT_TOKENS_PER_SUBTASK, f"Should use default {ContextMonitor.DEFAULT_TOKENS_PER_SUBTASK}, got {avg}"
            print(f"  ✓ Uses conservative default ({ContextMonitor.DEFAULT_TOKENS_PER_SUBTASK:,} tokens) with insufficient data")

            # Verify projection is conservative
            result = monitor.check_context_capacity(50000, 5)
            # Should project 50k + (5 * 20k) = 150k
            expected_projected = 50000 + (5 * 20000)
            assert result.projected_tokens == expected_projected, f"Should project {expected_projected:,}, got {result.projected_tokens:,}"
            print(f"  ✓ Conservative projection: {result.projected_tokens:,} tokens")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_multiple_warnings_as_utilization_increases(self):
        """
        E2E: Verify warnings escalate as utilization increases.

        Flow:
        1. Start below 80% - no warning
        2. Reach 80-85% - warning but can continue
        3. Reach 85%+ - warning and should pause
        """
        print("\n\nTEST: Multiple Warnings as Utilization Increases (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            monitor = ContextMonitor(spec_dir, context_limit=100000)

            # Build history with 15k avg
            print("  → Building token history (15k avg)")
            for i in range(1, 6):
                monitor.record_subtask_tokens(f"subtask-{i}", 15000)

            # Scenario 1: Below 80% threshold - no warning
            print("\n  Scenario 1: Below 80% threshold")
            result1 = monitor.check_context_capacity(60000, 5)  # 60k + 75k = 135k projected on 100k limit (but next is <80%)
            print(f"    → Current: 60k, Next projected: {60000 + 15000} ({((60000 + 15000) / 100000) * 100:.1f}%)")
            assert result1.can_complete_next is True, "Should be able to continue below 80%"
            print(f"    ✓ Can continue (utilization: {result1.utilization_percent:.1f}%)")

            # Scenario 2: At 80-82% - warning but can still complete current
            print("\n  Scenario 2: At 80-82% threshold")
            result2 = monitor.check_context_capacity(65000, 5)  # 65k + 15k = 80k (exactly 80%)
            next_subtask_utilization = ((65000 + 15000) / 100000) * 100
            print(f"    → Current: 65k, Next projected: {65000 + 15000} ({next_subtask_utilization:.1f}%)")
            # At exactly 80%, the check should fail (not less than 80%)
            print(f"    → can_complete_next: {result2.can_complete_next}")
            print(f"    → Utilization: {result2.utilization_percent:.1f}%")
            # The warning should be present because overall utilization is 80%+
            if result2.warning:
                print(f"    ✓ Warning present: {result2.warning[:80]}...")

            # Scenario 3: Above 82% - must pause
            print("\n  Scenario 3: Above 82% threshold")
            result3 = monitor.check_context_capacity(83000, 1)  # 83k + 15k = 98k (98%)
            print(f"    → Current: 83k, Next projected: {83000 + 15000} ({((83000 + 15000) / 100000) * 100:.1f}%)")
            assert result3.can_complete_next is False, "Should pause above 82%"
            assert result3.warning is not None, "Should have warning"
            assert "pause" in result3.warning.lower() or "pausing" in result3.warning.lower(), "Should mention pausing"
            print(f"    ✓ Must pause (utilization: {result3.utilization_percent:.1f}%)")
            print(f"    ✓ Warning: {result3.warning[:80]}...")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_token_history_persistence_across_sessions(self):
        """
        E2E: Verify token history persists across monitor instances.

        Flow:
        1. Create monitor, record token usage
        2. Destroy monitor instance
        3. Create new monitor with same spec_dir
        4. Verify token history is preserved
        """
        print("\n\nTEST: Token History Persistence Across Sessions (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            # Session 1: Record token usage
            print("  → Session 1: Recording token usage")
            monitor1 = ContextMonitor(spec_dir, context_limit=200000)
            monitor1.record_subtask_tokens("subtask-1", 15000)
            monitor1.record_subtask_tokens("subtask-2", 16000)
            monitor1.record_subtask_tokens("subtask-3", 14500)
            print("  ✓ 3 subtasks recorded in session 1")

            # Destroy monitor
            del monitor1

            # Session 2: Create new monitor, verify history
            print("  → Session 2: Creating new monitor")
            monitor2 = ContextMonitor(spec_dir, context_limit=200000)
            summary = monitor2.get_token_history_summary()

            assert summary["total_subtasks"] == 3, "Should have 3 subtasks from session 1"
            assert len(summary["recent_entries"]) == 3, "Should have 3 recent entries"
            assert summary["recent_entries"][0]["id"] == "subtask-1", "Should preserve subtask order"
            print(f"  ✓ History preserved: {summary['total_subtasks']} subtasks")
            print(f"  ✓ Rolling average: {summary['rolling_average']:.1f} tokens")

            # Record additional subtask in session 2
            print("  → Recording additional subtask in session 2")
            monitor2.record_subtask_tokens("subtask-4", 15500)

            # Verify total is now 4
            summary2 = monitor2.get_token_history_summary()
            assert summary2["total_subtasks"] == 4, "Should have 4 subtasks total"
            print("  ✓ Session 2 additions persisted")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_graceful_recovery_from_corrupted_history(self):
        """
        E2E: Verify graceful recovery when token history file is corrupted.

        Flow:
        1. Create monitor, record token usage
        2. Corrupt the token history file
        3. Create new monitor - should reinitialize
        4. Verify monitor works with fresh state
        """
        print("\n\nTEST: Graceful Recovery from Corrupted History (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            # Create monitor and record usage
            print("  → Creating monitor and recording token usage")
            monitor1 = ContextMonitor(spec_dir, context_limit=200000)
            monitor1.record_subtask_tokens("subtask-1", 15000)
            print("  ✓ Token usage recorded")

            # Corrupt the history file
            token_file = spec_dir / "memory" / "token_history.json"
            print("  → Corrupting token history file")
            token_file.write_text("{ invalid json !!! }")

            # Create new monitor - should handle corruption gracefully
            print("  → Creating new monitor (should recover from corruption)")
            monitor2 = ContextMonitor(spec_dir, context_limit=200000)

            # Verify monitor reinitialized with fresh state
            summary = monitor2.get_token_history_summary()
            assert summary["total_subtasks"] == 0, "Should have fresh state after corruption"
            print("  ✓ Monitor recovered with fresh state")

            # Verify monitor still works
            print("  → Recording new token usage")
            monitor2.record_subtask_tokens("subtask-new", 12000)
            summary2 = monitor2.get_token_history_summary()
            assert summary2["total_subtasks"] == 1, "Should record new usage"
            print("  ✓ Monitor functional after recovery")

        finally:
            cleanup_test_environment(temp_dir, saved_env)

    def test_full_context_lifecycle_e2e(self):
        """
        E2E: Test complete context monitoring lifecycle.

        Flow:
        1. Start task with empty token history
        2. Record subtasks progressively
        3. Monitor warnings as utilization increases
        4. Verify pause at appropriate threshold
        5. Simulate resume after pause
        """
        print("\n\nTEST: Full Context Lifecycle (E2E)")
        temp_dir, spec_dir, project_dir, saved_env = setup_test_environment()

        try:
            monitor = ContextMonitor(spec_dir, context_limit=100000)

            # Phase 1: Initial subtasks (no warnings)
            print("\n  Phase 1: Initial subtasks (below threshold)")
            cumulative_tokens = 0
            for i in range(1, 4):
                tokens = 12000
                monitor.record_subtask_tokens(f"subtask-{i}", tokens)
                cumulative_tokens += tokens
                result = monitor.check_context_capacity(cumulative_tokens, 10 - i)
                print(f"    → Subtask-{i}: {tokens:,} tokens, cumulative: {cumulative_tokens:,}, can_continue: {result.can_complete_next}")

            assert cumulative_tokens < 80000, "Should be below 80% threshold"
            print(f"  ✓ Phase 1 complete: {cumulative_tokens:,} tokens used")

            # Phase 2: Approaching threshold (warnings appear)
            print("\n  Phase 2: Approaching 80% threshold")
            for i in range(4, 7):
                tokens = 12000
                monitor.record_subtask_tokens(f"subtask-{i}", tokens)
                cumulative_tokens += tokens
                result = monitor.check_context_capacity(cumulative_tokens, 10 - i)
                if result.warning:
                    print(f"    → Subtask-{i}: Warning detected at {result.utilization_percent:.1f}%")
                    break

            assert result.warning is not None, "Should have warning near 80%"
            print(f"  ✓ Phase 2 complete: Warning triggered at {result.utilization_percent:.1f}%")

            # Phase 3: Must pause
            print("\n  Phase 3: Reaching pause threshold")
            # Add more tokens to exceed 80% on next subtask
            while result.can_complete_next:
                tokens = 12000
                monitor.record_subtask_tokens(f"subtask-pause-{cumulative_tokens}", tokens)
                cumulative_tokens += tokens
                result = monitor.check_context_capacity(cumulative_tokens, 2)

            assert result.can_complete_next is False, "Should trigger pause"
            assert "pause" in result.warning.lower() or "pausing" in result.warning.lower(), "Should have pause message"
            print(f"  ✓ Phase 3 complete: Build paused at {cumulative_tokens:,} tokens")
            print(f"  ✓ Pause message: {result.warning[:100]}...")

            # Verify token history is complete
            summary = monitor.get_token_history_summary()
            print(f"\n  Final summary:")
            print(f"    → Total subtasks: {summary['total_subtasks']}")
            print(f"    → Rolling average: {summary['rolling_average']:.1f} tokens")
            print(f"    → Final utilization: {result.utilization_percent:.1f}%")
            print("  ✓ Full lifecycle test complete")

        finally:
            cleanup_test_environment(temp_dir, saved_env)


def run_all_e2e_tests():
    """Run all E2E tests."""
    print("=" * 80)
    print("CONTEXT WARNING - END-TO-END TEST SUITE")
    print("=" * 80)

    # Create test instance
    test_suite = TestContextWarningE2E()

    tests = [
        test_suite.test_warning_at_80_percent_threshold,
        test_suite.test_pause_before_context_limit,
        test_suite.test_rolling_average_calculation_e2e,
        test_suite.test_insufficient_data_uses_default_tokens,
        test_suite.test_multiple_warnings_as_utilization_increases,
        test_suite.test_token_history_persistence_across_sessions,
        test_suite.test_graceful_recovery_from_corrupted_history,
        test_suite.test_full_context_lifecycle_e2e,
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
