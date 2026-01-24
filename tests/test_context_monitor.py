#!/usr/bin/env python3
"""
Tests for Context Monitor
=========================

Tests the context_monitor.py module functionality including:
- Token usage tracking per subtask
- Rolling average calculation
- Context capacity projection
- Warning thresholds
- Atomic file writes
"""

import json
import shutil
import tempfile
from pathlib import Path

import pytest

from services.context_monitor import CapacityCheck, ContextMonitor, SubtaskTokenUsage


class TestContextMonitorInit:
    """Tests for ContextMonitor initialization."""

    def test_creates_memory_directory(self):
        """Creates memory directory on initialization."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            assert monitor.memory_dir.exists()
            assert monitor.memory_dir == spec_dir / "memory"

    def test_creates_token_history_file(self):
        """Creates token history file on initialization."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            assert monitor.token_history_file.exists()

    def test_initializes_with_custom_context_limit(self):
        """Accepts custom context limit."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            custom_limit = 100000
            monitor = ContextMonitor(spec_dir, context_limit=custom_limit)

            assert monitor.context_limit == custom_limit

    def test_uses_default_context_limit(self):
        """Uses default context limit when not specified."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            assert monitor.context_limit == ContextMonitor.DEFAULT_CONTEXT_LIMIT

    def test_token_history_has_correct_structure(self):
        """Token history file has correct initial structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            history = monitor._load_token_history()
            assert "subtasks" in history
            assert "rolling_average" in history
            assert "metadata" in history
            assert isinstance(history["subtasks"], list)
            assert len(history["subtasks"]) == 0
            assert history["rolling_average"] is None


class TestRecordSubtaskTokens:
    """Tests for recording subtask token usage."""

    def test_records_single_subtask(self):
        """Records token usage for a single subtask."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            monitor.record_subtask_tokens("subtask-1", 15000)

            history = monitor._load_token_history()
            assert len(history["subtasks"]) == 1
            assert history["subtasks"][0]["id"] == "subtask-1"
            assert history["subtasks"][0]["tokens"] == 15000
            assert "timestamp" in history["subtasks"][0]

    def test_records_multiple_subtasks(self):
        """Records token usage for multiple subtasks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            monitor.record_subtask_tokens("subtask-1", 15000)
            monitor.record_subtask_tokens("subtask-2", 18000)
            monitor.record_subtask_tokens("subtask-3", 12000)

            history = monitor._load_token_history()
            assert len(history["subtasks"]) == 3
            assert history["subtasks"][0]["id"] == "subtask-1"
            assert history["subtasks"][1]["id"] == "subtask-2"
            assert history["subtasks"][2]["id"] == "subtask-3"

    def test_updates_rolling_average_with_sufficient_data(self):
        """Updates rolling average when enough data is available."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record 5 subtasks
            for i in range(5):
                monitor.record_subtask_tokens(f"subtask-{i}", 10000)

            history = monitor._load_token_history()
            assert history["rolling_average"] is not None
            assert history["rolling_average"] == 10000

    def test_rolling_average_calculation(self):
        """Calculates rolling average correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record varying token usage
            monitor.record_subtask_tokens("subtask-1", 10000)
            monitor.record_subtask_tokens("subtask-2", 20000)
            monitor.record_subtask_tokens("subtask-3", 15000)

            history = monitor._load_token_history()
            expected_avg = (10000 + 20000 + 15000) / 3
            assert history["rolling_average"] == expected_avg

    def test_rolling_window_limit(self):
        """Rolling average only considers last N subtasks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record more than ROLLING_WINDOW_SIZE subtasks
            window_size = ContextMonitor.ROLLING_WINDOW_SIZE
            for i in range(window_size + 5):
                monitor.record_subtask_tokens(f"subtask-{i}", 10000)

            # Last 5 subtasks with different values
            for i in range(5):
                monitor.record_subtask_tokens(f"subtask-extra-{i}", 20000)

            history = monitor._load_token_history()

            # Should only consider last ROLLING_WINDOW_SIZE entries
            recent_entries = history["subtasks"][-window_size:]
            expected_total = sum(s["tokens"] for s in recent_entries)
            expected_avg = expected_total / window_size

            assert abs(history["rolling_average"] - expected_avg) < 0.01


class TestGetRollingAverage:
    """Tests for getting rolling average token usage."""

    def test_returns_default_with_no_data(self):
        """Returns default value with no recorded subtasks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            avg = monitor.get_rolling_average()
            assert avg == ContextMonitor.DEFAULT_TOKENS_PER_SUBTASK

    def test_returns_default_with_insufficient_samples(self):
        """Returns default value with fewer than 5 samples."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record only 3 subtasks
            for i in range(3):
                monitor.record_subtask_tokens(f"subtask-{i}", 15000)

            avg = monitor.get_rolling_average()
            assert avg == ContextMonitor.DEFAULT_TOKENS_PER_SUBTASK

    def test_returns_rolling_average_with_sufficient_samples(self):
        """Returns rolling average with 5+ samples."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record 5 subtasks with 12000 tokens each
            for i in range(5):
                monitor.record_subtask_tokens(f"subtask-{i}", 12000)

            avg = monitor.get_rolling_average()
            assert avg == 12000

    def test_returns_integer_average(self):
        """Returns integer average even with fractional values."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record subtasks with values that produce fractional average
            monitor.record_subtask_tokens("subtask-1", 10000)
            monitor.record_subtask_tokens("subtask-2", 15000)
            monitor.record_subtask_tokens("subtask-3", 16000)
            monitor.record_subtask_tokens("subtask-4", 11000)
            monitor.record_subtask_tokens("subtask-5", 13000)

            avg = monitor.get_rolling_average()
            assert isinstance(avg, int)


class TestCheckContextCapacity:
    """Tests for context capacity checking."""

    def test_can_complete_next_with_low_usage(self):
        """Returns can_complete_next=True with low token usage."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            result = monitor.check_context_capacity(
                current_tokens=50000, subtasks_remaining=3
            )

            assert result.can_complete_next is True
            assert result.warning is None

    def test_warns_at_80_percent_threshold(self):
        """Warns when projected usage exceeds 80% threshold."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir, context_limit=100000)

            # Current: 70k, remaining: 2 subtasks × 20k default = 110k projected
            result = monitor.check_context_capacity(
                current_tokens=70000, subtasks_remaining=2
            )

            assert result.warning is not None
            assert "warning" in result.warning.lower() or "reached" in result.warning.lower()
            assert result.utilization_percent >= 80

    def test_cannot_complete_when_next_exceeds_threshold(self):
        """Returns can_complete_next=False when next subtask exceeds 80%."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir, context_limit=100000)

            # Current: 75k, next subtask would put us at 95k (over 80%)
            result = monitor.check_context_capacity(
                current_tokens=75000, subtasks_remaining=5
            )

            assert result.can_complete_next is False
            assert result.warning is not None
            assert "context limit reached" in result.warning.lower()

    def test_projected_tokens_calculation(self):
        """Calculates projected tokens correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record some history to get a known average
            for i in range(5):
                monitor.record_subtask_tokens(f"subtask-{i}", 10000)

            result = monitor.check_context_capacity(
                current_tokens=50000, subtasks_remaining=4
            )

            # Expected: 50000 + (4 × 10000) = 90000
            assert result.projected_tokens == 90000

    def test_utilization_percent_calculation(self):
        """Calculates utilization percentage correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir, context_limit=100000)

            # Record history
            for i in range(5):
                monitor.record_subtask_tokens(f"subtask-{i}", 10000)

            result = monitor.check_context_capacity(
                current_tokens=50000, subtasks_remaining=3
            )

            # Expected: (50000 + 3 × 10000) / 100000 = 80%
            expected_utilization = 80.0
            assert abs(result.utilization_percent - expected_utilization) < 0.1

    def test_capacity_check_with_zero_remaining(self):
        """Handles zero remaining subtasks correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            result = monitor.check_context_capacity(
                current_tokens=50000, subtasks_remaining=0
            )

            assert result.projected_tokens == 50000
            assert result.can_complete_next is True

    def test_capacity_check_structure(self):
        """Returns CapacityCheck with all required fields."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            result = monitor.check_context_capacity(
                current_tokens=50000, subtasks_remaining=5
            )

            assert isinstance(result, CapacityCheck)
            assert hasattr(result, "can_complete_next")
            assert hasattr(result, "current_tokens")
            assert hasattr(result, "projected_tokens")
            assert hasattr(result, "utilization_percent")
            assert hasattr(result, "warning")


class TestGetTokenHistorySummary:
    """Tests for getting token history summary."""

    def test_summary_with_no_data(self):
        """Returns correct summary with no recorded subtasks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            summary = monitor.get_token_history_summary()

            assert summary["total_subtasks"] == 0
            assert summary["rolling_average"] is None
            assert len(summary["recent_entries"]) == 0
            assert "metadata" in summary

    def test_summary_with_data(self):
        """Returns correct summary with recorded subtasks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record some subtasks
            for i in range(15):
                monitor.record_subtask_tokens(f"subtask-{i}", 10000 + (i * 1000))

            summary = monitor.get_token_history_summary()

            assert summary["total_subtasks"] == 15
            assert summary["rolling_average"] is not None
            assert len(summary["recent_entries"]) == 10  # Last 10 entries

    def test_recent_entries_limit(self):
        """Recent entries limited to last 10 subtasks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record 20 subtasks
            for i in range(20):
                monitor.record_subtask_tokens(f"subtask-{i}", 10000)

            summary = monitor.get_token_history_summary()

            assert len(summary["recent_entries"]) == 10
            # Verify it's the last 10
            assert summary["recent_entries"][0]["id"] == "subtask-10"
            assert summary["recent_entries"][-1]["id"] == "subtask-19"

    def test_summary_includes_metadata(self):
        """Summary includes metadata with timestamps."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            summary = monitor.get_token_history_summary()

            assert "metadata" in summary
            assert "created_at" in summary["metadata"]
            assert "last_updated" in summary["metadata"]


class TestResetHistory:
    """Tests for resetting token history."""

    def test_reset_clears_all_data(self):
        """Reset clears all token usage data."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record some data
            for i in range(10):
                monitor.record_subtask_tokens(f"subtask-{i}", 15000)

            # Verify data exists
            history = monitor._load_token_history()
            assert len(history["subtasks"]) == 10

            # Reset
            monitor.reset_history()

            # Verify data is cleared
            history = monitor._load_token_history()
            assert len(history["subtasks"]) == 0
            assert history["rolling_average"] is None

    def test_reset_preserves_file_structure(self):
        """Reset preserves correct file structure."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            monitor.reset_history()

            history = monitor._load_token_history()
            assert "subtasks" in history
            assert "rolling_average" in history
            assert "metadata" in history

    def test_reset_updates_metadata(self):
        """Reset updates metadata timestamps."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record some data
            monitor.record_subtask_tokens("subtask-1", 10000)

            # Get original metadata
            original_history = monitor._load_token_history()
            original_created = original_history["metadata"]["created_at"]

            # Reset
            monitor.reset_history()

            # Verify metadata was updated
            new_history = monitor._load_token_history()
            new_created = new_history["metadata"]["created_at"]

            # Created timestamp should be different after reset
            assert new_created != original_created


class TestFileCorruptionHandling:
    """Tests for handling corrupted or invalid files."""

    def test_recovers_from_corrupted_json(self):
        """Recovers gracefully from corrupted JSON file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Corrupt the file
            with open(monitor.token_history_file, "w") as f:
                f.write("{ invalid json }")

            # Should recover and reinitialize
            history = monitor._load_token_history()
            assert "subtasks" in history
            assert len(history["subtasks"]) == 0

    def test_recovers_from_missing_file(self):
        """Recovers gracefully from missing file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Delete the file
            monitor.token_history_file.unlink()

            # Should recover and reinitialize
            history = monitor._load_token_history()
            assert "subtasks" in history
            assert len(history["subtasks"]) == 0

    def test_atomic_write_prevents_corruption(self):
        """Atomic write pattern prevents file corruption."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Record data
            monitor.record_subtask_tokens("subtask-1", 10000)

            # Verify file is valid JSON
            with open(monitor.token_history_file) as f:
                data = json.load(f)
                assert "subtasks" in data

            # Temp file should not exist after write completes
            temp_file = monitor.token_history_file.with_suffix(".tmp")
            assert not temp_file.exists()


class TestDataclasses:
    """Tests for dataclass structures."""

    def test_subtask_token_usage_structure(self):
        """SubtaskTokenUsage has correct structure."""
        usage = SubtaskTokenUsage(
            subtask_id="subtask-1", tokens=15000, timestamp="2024-01-01T00:00:00"
        )

        assert usage.subtask_id == "subtask-1"
        assert usage.tokens == 15000
        assert usage.timestamp == "2024-01-01T00:00:00"

    def test_capacity_check_structure(self):
        """CapacityCheck has correct structure."""
        check = CapacityCheck(
            can_complete_next=True,
            current_tokens=50000,
            projected_tokens=70000,
            utilization_percent=35.0,
            warning=None,
        )

        assert check.can_complete_next is True
        assert check.current_tokens == 50000
        assert check.projected_tokens == 70000
        assert check.utilization_percent == 35.0
        assert check.warning is None

    def test_capacity_check_with_warning(self):
        """CapacityCheck supports optional warning."""
        check = CapacityCheck(
            can_complete_next=False,
            current_tokens=160000,
            projected_tokens=180000,
            utilization_percent=90.0,
            warning="Context limit reached",
        )

        assert check.can_complete_next is False
        assert check.warning == "Context limit reached"


class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    def test_handles_very_large_token_counts(self):
        """Handles very large token counts correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            large_tokens = 1_000_000
            monitor.record_subtask_tokens("subtask-1", large_tokens)

            history = monitor._load_token_history()
            assert history["subtasks"][0]["tokens"] == large_tokens

    def test_handles_zero_token_usage(self):
        """Handles zero token usage correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            monitor.record_subtask_tokens("subtask-1", 0)

            history = monitor._load_token_history()
            assert history["subtasks"][0]["tokens"] == 0

    def test_handles_negative_tokens_gracefully(self):
        """Records negative tokens (though shouldn't happen in practice)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            # Shouldn't happen, but test graceful handling
            monitor.record_subtask_tokens("subtask-1", -1000)

            history = monitor._load_token_history()
            assert history["subtasks"][0]["tokens"] == -1000

    def test_handles_very_long_subtask_ids(self):
        """Handles very long subtask IDs correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir)

            long_id = "subtask-" + ("x" * 1000)
            monitor.record_subtask_tokens(long_id, 15000)

            history = monitor._load_token_history()
            assert history["subtasks"][0]["id"] == long_id

    def test_capacity_check_at_exact_threshold(self):
        """Tests capacity check at exact 80% threshold."""
        with tempfile.TemporaryDirectory() as tmpdir:
            spec_dir = Path(tmpdir) / "spec"
            monitor = ContextMonitor(spec_dir, context_limit=100000)

            # Record history to establish average
            for i in range(5):
                monitor.record_subtask_tokens(f"subtask-{i}", 10000)

            # Set current to exactly hit 80% threshold with 3 remaining
            # 80000 / 100000 = 80%
            result = monitor.check_context_capacity(
                current_tokens=50000, subtasks_remaining=3
            )

            assert result.utilization_percent == 80.0
            assert result.warning is not None
