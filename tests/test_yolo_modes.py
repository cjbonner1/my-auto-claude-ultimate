"""Unit tests for yolo_modes.py.

Tests the YOLO Mode configuration and utilities including:
- YoloMode enum and its properties
- from_string() conversion
- get_effective_yolo_mode() calculation for different modes
- should_trigger_review() periodic review triggering
- get_yolo_mode_description() human-readable descriptions
- calculate_completion_percentage() progress calculation
- get_yolo_mode_status() comprehensive status information
"""

from __future__ import annotations

import unittest

from yolo_modes import (
    YOLO_REVIEW_INTERVAL,
    YOLO_STAGED_THRESHOLD,
    YoloMode,
    calculate_completion_percentage,
    get_effective_yolo_mode,
    get_yolo_mode_description,
    get_yolo_mode_status,
    should_trigger_review,
)


class TestYoloModeEnum(unittest.TestCase):
    """Tests for the YoloMode enum."""

    def test_enum_values(self):
        """Test YoloMode enum values."""
        self.assertEqual(YoloMode.STANDARD.value, "standard")
        self.assertEqual(YoloMode.YOLO.value, "yolo")
        self.assertEqual(YoloMode.YOLO_REVIEW.value, "yolo_review")
        self.assertEqual(YoloMode.YOLO_STAGED.value, "yolo_staged")

    def test_enum_count(self):
        """Test that YoloMode has exactly 4 variants."""
        self.assertEqual(len(YoloMode), 4)


class TestYoloModeFromString(unittest.TestCase):
    """Tests for the YoloMode.from_string() class method."""

    def test_from_string_standard(self):
        """Test converting 'standard' string to YoloMode."""
        self.assertEqual(YoloMode.from_string("standard"), YoloMode.STANDARD)

    def test_from_string_yolo(self):
        """Test converting 'yolo' string to YoloMode."""
        self.assertEqual(YoloMode.from_string("yolo"), YoloMode.YOLO)

    def test_from_string_yolo_review(self):
        """Test converting 'yolo_review' string to YoloMode."""
        self.assertEqual(YoloMode.from_string("yolo_review"), YoloMode.YOLO_REVIEW)

    def test_from_string_yolo_staged(self):
        """Test converting 'yolo_staged' string to YoloMode."""
        self.assertEqual(YoloMode.from_string("yolo_staged"), YoloMode.YOLO_STAGED)

    def test_from_string_case_insensitive(self):
        """Test that from_string is case-insensitive."""
        self.assertEqual(YoloMode.from_string("YOLO"), YoloMode.YOLO)
        self.assertEqual(YoloMode.from_string("STANDARD"), YoloMode.STANDARD)
        self.assertEqual(YoloMode.from_string("Yolo_Review"), YoloMode.YOLO_REVIEW)
        self.assertEqual(YoloMode.from_string("YOLO_STAGED"), YoloMode.YOLO_STAGED)

    def test_from_string_none(self):
        """Test that None defaults to STANDARD."""
        self.assertEqual(YoloMode.from_string(None), YoloMode.STANDARD)

    def test_from_string_invalid(self):
        """Test that invalid string defaults to STANDARD."""
        self.assertEqual(YoloMode.from_string("invalid"), YoloMode.STANDARD)
        self.assertEqual(YoloMode.from_string(""), YoloMode.STANDARD)
        self.assertEqual(YoloMode.from_string("unknown_mode"), YoloMode.STANDARD)


class TestYoloModeSkipTesting(unittest.TestCase):
    """Tests for the YoloMode.skip_testing property."""

    def test_standard_does_not_skip(self):
        """Test that STANDARD mode does not skip testing."""
        self.assertFalse(YoloMode.STANDARD.skip_testing)

    def test_yolo_skips_testing(self):
        """Test that YOLO mode skips testing."""
        self.assertTrue(YoloMode.YOLO.skip_testing)

    def test_yolo_review_skips_testing(self):
        """Test that YOLO_REVIEW mode skips testing."""
        self.assertTrue(YoloMode.YOLO_REVIEW.skip_testing)

    def test_yolo_staged_does_not_skip(self):
        """Test that YOLO_STAGED mode does not skip testing (it's conditional)."""
        self.assertFalse(YoloMode.YOLO_STAGED.skip_testing)


class TestYoloModeRequiresReview(unittest.TestCase):
    """Tests for the YoloMode.requires_review property."""

    def test_standard_no_review(self):
        """Test that STANDARD mode does not require periodic reviews."""
        self.assertFalse(YoloMode.STANDARD.requires_review)

    def test_yolo_no_review(self):
        """Test that YOLO mode does not require periodic reviews."""
        self.assertFalse(YoloMode.YOLO.requires_review)

    def test_yolo_review_requires_review(self):
        """Test that YOLO_REVIEW mode requires periodic reviews."""
        self.assertTrue(YoloMode.YOLO_REVIEW.requires_review)

    def test_yolo_staged_no_review(self):
        """Test that YOLO_STAGED mode does not require periodic reviews."""
        self.assertFalse(YoloMode.YOLO_STAGED.requires_review)


class TestYoloModeIsStaged(unittest.TestCase):
    """Tests for the YoloMode.is_staged property."""

    def test_standard_not_staged(self):
        """Test that STANDARD mode is not staged."""
        self.assertFalse(YoloMode.STANDARD.is_staged)

    def test_yolo_not_staged(self):
        """Test that YOLO mode is not staged."""
        self.assertFalse(YoloMode.YOLO.is_staged)

    def test_yolo_review_not_staged(self):
        """Test that YOLO_REVIEW mode is not staged."""
        self.assertFalse(YoloMode.YOLO_REVIEW.is_staged)

    def test_yolo_staged_is_staged(self):
        """Test that YOLO_STAGED mode is staged."""
        self.assertTrue(YoloMode.YOLO_STAGED.is_staged)


class TestGetEffectiveYoloMode(unittest.TestCase):
    """Tests for the get_effective_yolo_mode function."""

    def test_standard_mode_always_runs_tests(self):
        """Test that STANDARD mode always enables testing."""
        effective, skip = get_effective_yolo_mode(YoloMode.STANDARD, 0, 10)
        self.assertEqual(effective, YoloMode.STANDARD)
        self.assertFalse(skip)

        effective, skip = get_effective_yolo_mode(YoloMode.STANDARD, 5, 10)
        self.assertEqual(effective, YoloMode.STANDARD)
        self.assertFalse(skip)

        effective, skip = get_effective_yolo_mode(YoloMode.STANDARD, 10, 10)
        self.assertEqual(effective, YoloMode.STANDARD)
        self.assertFalse(skip)

    def test_yolo_mode_always_skips_tests(self):
        """Test that YOLO mode always skips testing."""
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO, 0, 10)
        self.assertEqual(effective, YoloMode.YOLO)
        self.assertTrue(skip)

        effective, skip = get_effective_yolo_mode(YoloMode.YOLO, 10, 10)
        self.assertEqual(effective, YoloMode.YOLO)
        self.assertTrue(skip)

    def test_yolo_review_mode_always_skips_tests(self):
        """Test that YOLO_REVIEW mode always skips testing."""
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_REVIEW, 0, 10)
        self.assertEqual(effective, YoloMode.YOLO_REVIEW)
        self.assertTrue(skip)

        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_REVIEW, 10, 10)
        self.assertEqual(effective, YoloMode.YOLO_REVIEW)
        self.assertTrue(skip)

    def test_yolo_staged_skips_before_threshold(self):
        """Test that YOLO_STAGED skips testing before 75% completion."""
        # 0% completion
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_STAGED, 0, 10)
        self.assertEqual(effective, YoloMode.YOLO_STAGED)
        self.assertTrue(skip)

        # 50% completion
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_STAGED, 5, 10)
        self.assertEqual(effective, YoloMode.YOLO_STAGED)
        self.assertTrue(skip)

        # 70% completion (just under threshold)
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_STAGED, 7, 10)
        self.assertEqual(effective, YoloMode.YOLO_STAGED)
        self.assertTrue(skip)

    def test_yolo_staged_enables_at_threshold(self):
        """Test that YOLO_STAGED enables testing at exactly 75% completion."""
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_STAGED, 75, 100)
        self.assertEqual(effective, YoloMode.STANDARD)
        self.assertFalse(skip)

    def test_yolo_staged_enables_after_threshold(self):
        """Test that YOLO_STAGED enables testing after 75% completion."""
        # 80% completion
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_STAGED, 8, 10)
        self.assertEqual(effective, YoloMode.STANDARD)
        self.assertFalse(skip)

        # 100% completion
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_STAGED, 10, 10)
        self.assertEqual(effective, YoloMode.STANDARD)
        self.assertFalse(skip)

    def test_yolo_staged_with_zero_total_tasks(self):
        """Test that YOLO_STAGED with zero total tasks defaults to skipping."""
        effective, skip = get_effective_yolo_mode(YoloMode.YOLO_STAGED, 0, 0)
        self.assertEqual(effective, YoloMode.YOLO_STAGED)
        self.assertTrue(skip)

    def test_default_values(self):
        """Test get_effective_yolo_mode with default parameter values."""
        effective, skip = get_effective_yolo_mode(YoloMode.STANDARD)
        self.assertEqual(effective, YoloMode.STANDARD)
        self.assertFalse(skip)


class TestShouldTriggerReview(unittest.TestCase):
    """Tests for the should_trigger_review function."""

    def test_standard_never_triggers(self):
        """Test that STANDARD mode never triggers review."""
        self.assertFalse(should_trigger_review(YoloMode.STANDARD, 5))
        self.assertFalse(should_trigger_review(YoloMode.STANDARD, 10))

    def test_yolo_never_triggers(self):
        """Test that YOLO mode never triggers review."""
        self.assertFalse(should_trigger_review(YoloMode.YOLO, 5))
        self.assertFalse(should_trigger_review(YoloMode.YOLO, 10))

    def test_yolo_staged_never_triggers(self):
        """Test that YOLO_STAGED mode never triggers review."""
        self.assertFalse(should_trigger_review(YoloMode.YOLO_STAGED, 5))
        self.assertFalse(should_trigger_review(YoloMode.YOLO_STAGED, 10))

    def test_yolo_review_triggers_at_interval(self):
        """Test that YOLO_REVIEW triggers at every N tasks."""
        # Should trigger at multiples of YOLO_REVIEW_INTERVAL (5)
        self.assertTrue(should_trigger_review(YoloMode.YOLO_REVIEW, 5))
        self.assertTrue(should_trigger_review(YoloMode.YOLO_REVIEW, 10))
        self.assertTrue(should_trigger_review(YoloMode.YOLO_REVIEW, 15))

    def test_yolo_review_no_trigger_between_intervals(self):
        """Test that YOLO_REVIEW doesn't trigger between intervals."""
        self.assertFalse(should_trigger_review(YoloMode.YOLO_REVIEW, 1))
        self.assertFalse(should_trigger_review(YoloMode.YOLO_REVIEW, 2))
        self.assertFalse(should_trigger_review(YoloMode.YOLO_REVIEW, 3))
        self.assertFalse(should_trigger_review(YoloMode.YOLO_REVIEW, 4))
        self.assertFalse(should_trigger_review(YoloMode.YOLO_REVIEW, 6))
        self.assertFalse(should_trigger_review(YoloMode.YOLO_REVIEW, 7))

    def test_yolo_review_no_trigger_at_zero(self):
        """Test that YOLO_REVIEW doesn't trigger at 0 completed tasks."""
        self.assertFalse(should_trigger_review(YoloMode.YOLO_REVIEW, 0))


class TestGetYoloModeDescription(unittest.TestCase):
    """Tests for the get_yolo_mode_description function."""

    def test_standard_description(self):
        """Test description for STANDARD mode."""
        desc = get_yolo_mode_description(YoloMode.STANDARD)
        self.assertIn("Full testing", desc)
        self.assertIn("enabled", desc.lower())

    def test_yolo_description(self):
        """Test description for YOLO mode."""
        desc = get_yolo_mode_description(YoloMode.YOLO)
        self.assertIn("skip", desc.lower())
        self.assertIn("testing", desc.lower())

    def test_yolo_review_description(self):
        """Test description for YOLO_REVIEW mode."""
        desc = get_yolo_mode_description(YoloMode.YOLO_REVIEW)
        self.assertIn("review", desc.lower())
        self.assertIn("5", desc)  # Review interval

    def test_yolo_staged_description(self):
        """Test description for YOLO_STAGED mode."""
        desc = get_yolo_mode_description(YoloMode.YOLO_STAGED)
        self.assertIn("75%", desc)
        self.assertIn("staged", desc.lower())


class TestCalculateCompletionPercentage(unittest.TestCase):
    """Tests for the calculate_completion_percentage function."""

    def test_zero_completion(self):
        """Test 0% completion."""
        self.assertEqual(calculate_completion_percentage(0, 10), 0.0)

    def test_partial_completion(self):
        """Test partial completion percentages."""
        self.assertEqual(calculate_completion_percentage(5, 10), 0.5)
        self.assertEqual(calculate_completion_percentage(7, 10), 0.7)
        self.assertAlmostEqual(calculate_completion_percentage(1, 3), 1/3)

    def test_full_completion(self):
        """Test 100% completion."""
        self.assertEqual(calculate_completion_percentage(10, 10), 1.0)

    def test_over_completion_capped(self):
        """Test that completion is capped at 1.0."""
        self.assertEqual(calculate_completion_percentage(15, 10), 1.0)

    def test_zero_total_tasks(self):
        """Test that zero total tasks returns 0.0."""
        self.assertEqual(calculate_completion_percentage(0, 0), 0.0)
        self.assertEqual(calculate_completion_percentage(5, 0), 0.0)


class TestGetYoloModeStatus(unittest.TestCase):
    """Tests for the get_yolo_mode_status function."""

    def test_standard_mode_status(self):
        """Test status for STANDARD mode."""
        status = get_yolo_mode_status(YoloMode.STANDARD, 5, 10)

        self.assertEqual(status["configured_mode"], "standard")
        self.assertEqual(status["effective_mode"], "standard")
        self.assertFalse(status["skip_testing"])
        self.assertEqual(status["completion_percentage"], 0.5)
        self.assertFalse(status["threshold_reached"])
        self.assertFalse(status["review_due"])
        self.assertIn("description", status)

    def test_yolo_mode_status(self):
        """Test status for YOLO mode."""
        status = get_yolo_mode_status(YoloMode.YOLO, 5, 10)

        self.assertEqual(status["configured_mode"], "yolo")
        self.assertEqual(status["effective_mode"], "yolo")
        self.assertTrue(status["skip_testing"])
        self.assertFalse(status["review_due"])

    def test_yolo_review_mode_status_with_review_due(self):
        """Test status for YOLO_REVIEW mode when review is due."""
        status = get_yolo_mode_status(YoloMode.YOLO_REVIEW, 5, 10)

        self.assertEqual(status["configured_mode"], "yolo_review")
        self.assertEqual(status["effective_mode"], "yolo_review")
        self.assertTrue(status["skip_testing"])
        self.assertTrue(status["review_due"])

    def test_yolo_review_mode_status_no_review_due(self):
        """Test status for YOLO_REVIEW mode when review is not due."""
        status = get_yolo_mode_status(YoloMode.YOLO_REVIEW, 3, 10)

        self.assertEqual(status["configured_mode"], "yolo_review")
        self.assertFalse(status["review_due"])

    def test_yolo_staged_before_threshold(self):
        """Test status for YOLO_STAGED before 75% threshold."""
        status = get_yolo_mode_status(YoloMode.YOLO_STAGED, 7, 10)

        self.assertEqual(status["configured_mode"], "yolo_staged")
        self.assertEqual(status["effective_mode"], "yolo_staged")
        self.assertTrue(status["skip_testing"])
        self.assertEqual(status["completion_percentage"], 0.7)
        self.assertFalse(status["threshold_reached"])

    def test_yolo_staged_after_threshold(self):
        """Test status for YOLO_STAGED after 75% threshold."""
        status = get_yolo_mode_status(YoloMode.YOLO_STAGED, 8, 10)

        self.assertEqual(status["configured_mode"], "yolo_staged")
        self.assertEqual(status["effective_mode"], "standard")  # Switches to standard
        self.assertFalse(status["skip_testing"])
        self.assertEqual(status["completion_percentage"], 0.8)
        self.assertTrue(status["threshold_reached"])

    def test_status_with_default_values(self):
        """Test status with default parameter values."""
        status = get_yolo_mode_status(YoloMode.STANDARD)

        self.assertEqual(status["configured_mode"], "standard")
        self.assertEqual(status["completion_percentage"], 0.0)
        self.assertFalse(status["threshold_reached"])


class TestConstants(unittest.TestCase):
    """Tests for module constants."""

    def test_yolo_review_interval(self):
        """Test YOLO_REVIEW_INTERVAL constant value."""
        self.assertEqual(YOLO_REVIEW_INTERVAL, 5)

    def test_yolo_staged_threshold(self):
        """Test YOLO_STAGED_THRESHOLD constant value."""
        self.assertEqual(YOLO_STAGED_THRESHOLD, 0.75)


if __name__ == "__main__":
    unittest.main()
