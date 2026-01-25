#!/usr/bin/env python3
"""
Integration Tests for Context Monitor ↔ Coder.py
=================================================

Tests the integration between ContextMonitor and coder.py agent loop:
- Token usage recorded after subtask completion
- Context capacity checked before next subtask starts
- Build pauses at 80% threshold
- Rolling average calculated correctly
- Warnings emitted at appropriate utilization levels
"""

import json
from pathlib import Path

import pytest

from services.context_monitor import CapacityCheck, ContextMonitor, SubtaskTokenUsage


@pytest.fixture
def test_spec_dir(tmp_path):
    """Create a temporary spec directory for testing."""
    spec_dir = tmp_path / "specs" / "001-test-feature"
    spec_dir.mkdir(parents=True)
    return spec_dir


@pytest.fixture
def context_monitor(test_spec_dir):
    """Create a ContextMonitor instance for testing."""
    return ContextMonitor(test_spec_dir)


class TestContextMonitorCoderIntegration:
    """Tests for ContextMonitor integration with coder.py main loop."""

    def test_monitor_initializes_memory_directory(self, context_monitor, test_spec_dir):
        """Context monitor creates memory directory on initialization."""
        memory_dir = test_spec_dir / "memory"
        assert memory_dir.exists()
        assert memory_dir.is_dir()

    def test_monitor_creates_initial_history_file(self, context_monitor, test_spec_dir):
        """Context monitor creates token_history.json on initialization."""
        history_file = test_spec_dir / "memory" / "token_history.json"
        assert history_file.exists()

        # Verify initial history structure
        with open(history_file, encoding="utf-8") as f:
            history = json.load(f)

        assert history["subtasks"] == []
        assert history["rolling_average"] is None
        assert "metadata" in history


class TestTokenRecordingAfterSubtask:
    """Tests for token usage recording after subtask completion."""

    def test_records_token_usage_after_subtask(self, context_monitor, test_spec_dir):
        """Token usage recorded after subtask completes."""
        # Simulate completing a subtask with 15000 tokens
        context_monitor.record_subtask_tokens("subtask-1-1", 15000)

        # Verify token recorded in history
        history = context_monitor._load_token_history()
        assert len(history["subtasks"]) == 1
        assert history["subtasks"][0]["id"] == "subtask-1-1"
        assert history["subtasks"][0]["tokens"] == 15000

    def test_records_multiple_subtasks(self, context_monitor):
        """Token usage tracked across multiple subtasks."""
        # Record 5 subtasks
        subtasks_tokens = [
            ("subtask-1-1", 15000),
            ("subtask-1-2", 18000),
            ("subtask-1-3", 16000),
            ("subtask-1-4", 17000),
            ("subtask-1-5", 19000),
        ]

        for subtask_id, tokens in subtasks_tokens:
            context_monitor.record_subtask_tokens(subtask_id, tokens)

        # Verify all recorded
        history = context_monitor._load_token_history()
        assert len(history["subtasks"]) == 5

        # Verify correct token counts
        for i, (subtask_id, tokens) in enumerate(subtasks_tokens):
            assert history["subtasks"][i]["id"] == subtask_id
            assert history["subtasks"][i]["tokens"] == tokens

    def test_calculates_rolling_average(self, context_monitor):
        """Rolling average calculated after sufficient samples."""
        # Record 5 subtasks (minimum for rolling average)
        for i in range(1, 6):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 15000 + i * 1000)

        # Verify rolling average calculated
        avg = context_monitor.get_rolling_average()
        # Average of [16000, 17000, 18000, 19000, 20000] = 18000
        assert avg == 18000

    def test_uses_default_tokens_with_insufficient_data(self, context_monitor):
        """Uses default token count when < 5 samples."""
        # Record only 3 subtasks
        context_monitor.record_subtask_tokens("subtask-1", 10000)
        context_monitor.record_subtask_tokens("subtask-2", 12000)
        context_monitor.record_subtask_tokens("subtask-3", 11000)

        # Should use default (20000) instead of calculated average
        avg = context_monitor.get_rolling_average()
        assert avg == ContextMonitor.DEFAULT_TOKENS_PER_SUBTASK


class TestContextCapacityChecks:
    """Tests for context capacity checks before next subtask."""

    def test_capacity_check_returns_true_under_threshold(self, context_monitor):
        """Returns can_complete_next=True when under 80% threshold."""
        # Setup: Record history to establish 5k average
        for i in range(5):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 5000)

        # Current: 100k tokens, 10 subtasks remaining @ 5k each = 150k projected
        # 150k / 200k = 75% utilization (under 80%)
        result = context_monitor.check_context_capacity(
            current_tokens=100000,
            subtasks_remaining=10,
        )

        assert result.can_complete_next is True
        assert result.current_tokens == 100000
        assert result.warning is None  # No warning under 80%

    def test_capacity_check_warns_at_80_percent(self, context_monitor):
        """Warns when projected usage >= 80% but can still complete next."""
        # Record some history to establish average (use 10k per subtask)
        for i in range(5):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 10000)

        # Current: 150k tokens, 5 subtasks remaining @ 10k each = 200k projected
        # 200k / 200k = 100% utilization
        result = context_monitor.check_context_capacity(
            current_tokens=150000,
            subtasks_remaining=5,
        )

        # Should warn but still allow completion if next subtask fits under 80%
        # Next subtask: 150k + 10k = 160k < 160k (80% of 200k)
        # So can_complete_next depends on next subtask, not total projection
        assert result.warning is not None
        assert "warning" in result.warning.lower() or "limit" in result.warning.lower()
        assert result.utilization_percent >= 80.0

    def test_capacity_check_returns_false_at_threshold(self, context_monitor):
        """Returns can_complete_next=False when next subtask exceeds 80%."""
        # Record history to establish average (use 20k per subtask)
        for i in range(5):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 20000)

        # Current: 155k tokens, 5 subtasks remaining @ 20k each = 255k projected
        # Next subtask: 155k + 20k = 175k > 160k (80% of 200k)
        result = context_monitor.check_context_capacity(
            current_tokens=155000,
            subtasks_remaining=5,
        )

        assert result.can_complete_next is False
        assert result.warning is not None
        assert "pause" in result.warning.lower() or "limit" in result.warning.lower()

    def test_projects_usage_correctly(self, context_monitor):
        """Projected usage calculated correctly."""
        # Record 5 subtasks with average of 15k
        for i in range(5):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 15000)

        # Current: 100k, 8 remaining @ 15k each = 220k projected
        result = context_monitor.check_context_capacity(
            current_tokens=100000,
            subtasks_remaining=8,
        )

        expected_projected = 100000 + (8 * 15000)  # 220000
        assert result.projected_tokens == expected_projected
        assert result.utilization_percent == (220000 / 200000) * 100  # 110%


class TestCoderLoopCapacityIntegration:
    """Tests simulating coder.py agent loop capacity checking patterns."""

    def test_capacity_checked_after_each_subtask(self, context_monitor):
        """Capacity checked after each subtask completion in agent loop."""
        # Simulate processing 10 subtasks, checking capacity after each
        for i in range(1, 11):
            # Record subtask token usage
            context_monitor.record_subtask_tokens(f"subtask-{i}", 15000)

            # Calculate cumulative tokens (as coder.py does)
            history = context_monitor._load_token_history()
            cumulative_tokens = sum(entry["tokens"] for entry in history["subtasks"])

            # Check capacity for remaining subtasks
            remaining = 20 - i  # Assume 20 total subtasks
            capacity_check = context_monitor.check_context_capacity(
                current_tokens=cumulative_tokens,
                subtasks_remaining=remaining,
            )

            # Early subtasks should pass capacity check
            if i <= 5:
                assert capacity_check.can_complete_next is True

    def test_build_pauses_at_capacity_limit(self, context_monitor):
        """Build pauses gracefully when capacity limit reached."""
        # Record 8 subtasks with 20k tokens each (160k total)
        for i in range(1, 9):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 20000)

        # Calculate cumulative (as coder.py does)
        history = context_monitor._load_token_history()
        cumulative_tokens = sum(entry["tokens"] for entry in history["subtasks"])

        # Check capacity for next subtask (12 remaining)
        # Current: 160k, next: 160k + 20k = 180k > 160k (80% threshold)
        capacity_check = context_monitor.check_context_capacity(
            current_tokens=cumulative_tokens,
            subtasks_remaining=12,
        )

        # Should indicate pause needed
        assert capacity_check.can_complete_next is False
        assert capacity_check.warning is not None
        assert capacity_check.current_tokens == cumulative_tokens

    def test_warning_messages_at_different_thresholds(self, context_monitor):
        """Different warning messages at different utilization levels."""
        # Set up rolling average
        for i in range(5):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 10000)

        # Test at 70% (no warning)
        result_70 = context_monitor.check_context_capacity(
            current_tokens=120000,  # 120k current
            subtasks_remaining=2,  # +20k projected = 140k (70%)
        )
        assert result_70.warning is None

        # Test at 85% (warning)
        result_85 = context_monitor.check_context_capacity(
            current_tokens=150000,  # 150k current
            subtasks_remaining=2,  # +20k projected = 170k (85%)
        )
        assert result_85.warning is not None

        # Test at 95% (cannot complete)
        result_95 = context_monitor.check_context_capacity(
            current_tokens=170000,  # 170k current
            subtasks_remaining=2,  # +20k projected = 190k (95%)
        )
        assert result_95.warning is not None
        assert result_95.can_complete_next is False


class TestRollingAverageCalculation:
    """Tests for rolling average calculation over subtask window."""

    def test_rolling_average_over_last_20_subtasks(self, context_monitor):
        """Rolling average calculated over last 20 subtasks only."""
        # Record 30 subtasks with increasing token counts
        for i in range(30):
            # First 10: 10k each, Next 20: 20k each
            tokens = 10000 if i < 10 else 20000
            context_monitor.record_subtask_tokens(f"subtask-{i}", tokens)

        # Rolling average should only consider last 20 (all 20k)
        avg = context_monitor.get_rolling_average()
        assert avg == 20000  # All last 20 are 20k

    def test_rolling_average_updates_after_each_subtask(self, context_monitor):
        """Rolling average recalculated after each new subtask."""
        # Record first 5 subtasks @ 15k each
        for i in range(5):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 15000)

        avg1 = context_monitor.get_rolling_average()
        assert avg1 == 15000

        # Record next 5 @ 25k each (now average should be 20k)
        for i in range(5, 10):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 25000)

        avg2 = context_monitor.get_rolling_average()
        assert avg2 == 20000  # (5*15k + 5*25k) / 10 = 20k


class TestTokenHistoryPersistence:
    """Tests for token history persistence across sessions."""

    def test_history_persists_across_monitor_instances(self, test_spec_dir):
        """Token history persisted and reloaded across sessions."""
        # First session: record tokens
        monitor1 = ContextMonitor(test_spec_dir)
        monitor1.record_subtask_tokens("subtask-1", 15000)
        monitor1.record_subtask_tokens("subtask-2", 18000)

        # Second session: verify history preserved
        monitor2 = ContextMonitor(test_spec_dir)
        history = monitor2._load_token_history()

        assert len(history["subtasks"]) == 2
        assert history["subtasks"][0]["tokens"] == 15000
        assert history["subtasks"][1]["tokens"] == 18000

    def test_history_file_is_valid_json(self, context_monitor, test_spec_dir):
        """Token history file is always valid JSON (atomic writes)."""
        # Record some tokens
        context_monitor.record_subtask_tokens("subtask-1", 15000)

        # Verify file is valid JSON
        history_file = test_spec_dir / "memory" / "token_history.json"
        with open(history_file, encoding="utf-8") as f:
            history = json.load(f)  # Should not raise JSONDecodeError

        assert history["subtasks"][0]["tokens"] == 15000

    def test_metadata_timestamps_update(self, context_monitor, test_spec_dir):
        """Metadata timestamps update on each token record."""
        # First record
        context_monitor.record_subtask_tokens("subtask-1", 15000)

        history_file = test_spec_dir / "memory" / "token_history.json"
        with open(history_file, encoding="utf-8") as f:
            history1 = json.load(f)

        # Second record
        context_monitor.record_subtask_tokens("subtask-2", 18000)

        with open(history_file, encoding="utf-8") as f:
            history2 = json.load(f)

        # Verify last_updated timestamp changed
        assert history1["metadata"]["last_updated"] != history2["metadata"]["last_updated"]


class TestEdgeCases:
    """Tests for edge cases in context monitor integration."""

    def test_handles_zero_remaining_subtasks(self, context_monitor):
        """Handles capacity check with 0 remaining subtasks."""
        result = context_monitor.check_context_capacity(
            current_tokens=150000,
            subtasks_remaining=0,
        )

        # Should indicate completion possible (no more subtasks)
        assert result.can_complete_next is True
        assert result.projected_tokens == 150000  # No additional tokens

    def test_handles_very_large_token_counts(self, context_monitor):
        """Handles very large token counts gracefully."""
        # Record subtask with large token count
        context_monitor.record_subtask_tokens("subtask-1", 100000)

        result = context_monitor.check_context_capacity(
            current_tokens=150000,
            subtasks_remaining=5,
        )

        # Should project correctly even with large counts
        assert result.projected_tokens > result.current_tokens

    def test_handles_empty_history(self, context_monitor):
        """Handles capacity check with no token history."""
        # No tokens recorded yet
        result = context_monitor.check_context_capacity(
            current_tokens=50000,
            subtasks_remaining=10,
        )

        # Should use default token estimate
        assert result.projected_tokens == 50000 + (10 * ContextMonitor.DEFAULT_TOKENS_PER_SUBTASK)

    def test_reset_history_clears_all_data(self, context_monitor):
        """reset_history() clears all token data."""
        # Record some tokens
        for i in range(5):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 15000)

        # Reset
        context_monitor.reset_history()

        # Verify cleared
        history = context_monitor._load_token_history()
        assert len(history["subtasks"]) == 0
        assert history["rolling_average"] is None

    def test_handles_corrupted_history_file(self, context_monitor, test_spec_dir):
        """Recovers gracefully from corrupted history file."""
        # Write invalid JSON to history file
        history_file = test_spec_dir / "memory" / "token_history.json"
        with open(history_file, "w", encoding="utf-8") as f:
            f.write("{ invalid json }")

        # Should reinitialize on next load
        history = context_monitor._load_token_history()
        assert history["subtasks"] == []
        assert history["rolling_average"] is None


class TestHistorySummary:
    """Tests for token history summary functionality."""

    def test_get_history_summary(self, context_monitor):
        """get_token_history_summary() returns correct summary."""
        # Record 15 subtasks
        for i in range(15):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 15000 + i * 1000)

        summary = context_monitor.get_token_history_summary()

        assert summary["total_subtasks"] == 15
        assert summary["rolling_average"] is not None
        assert len(summary["recent_entries"]) == 10  # Last 10 entries
        assert "metadata" in summary

    def test_summary_shows_recent_entries(self, context_monitor):
        """Summary shows last 10 entries correctly."""
        # Record 20 subtasks
        for i in range(20):
            context_monitor.record_subtask_tokens(f"subtask-{i}", 10000 + i * 1000)

        summary = context_monitor.get_token_history_summary()
        recent = summary["recent_entries"]

        # Should show subtask-10 through subtask-19
        assert len(recent) == 10
        assert recent[0]["id"] == "subtask-10"
        assert recent[-1]["id"] == "subtask-19"
