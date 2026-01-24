"""Unit tests for rules_loader.py.

Tests the rules loading system including:
- Rules directory path resolution
- Loading individual rule files
- Loading all rules from directory
- Formatting rules for prompt injection
- Listing available rules
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from prompts_pkg.rules_loader import (
    _get_rules_dir,
    _load_rule_file,
    get_rules_content_for_prompt,
    list_available_rules,
    load_all_rules,
)


class TestGetRulesDir(unittest.TestCase):
    """Tests for the _get_rules_dir function."""

    def test_default_path(self):
        """Test _get_rules_dir returns correct default path."""
        rules_dir = _get_rules_dir()
        self.assertEqual(rules_dir.name, "rules")
        self.assertEqual(rules_dir.parent.name, "backend")

    def test_custom_path(self):
        """Test _get_rules_dir with custom backend_dir."""
        custom_dir = Path("/custom/backend")
        rules_dir = _get_rules_dir(custom_dir)
        self.assertEqual(rules_dir, Path("/custom/backend/rules"))


class TestLoadRuleFile(unittest.TestCase):
    """Tests for the _load_rule_file function."""

    def test_load_valid_rule_file(self):
        """Test loading a valid rule markdown file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            rule_path = Path(tmpdir) / "coding-style.md"
            rule_content = "# Coding Style\n\nFollow these guidelines..."
            rule_path.write_text(rule_content)

            name, content = _load_rule_file(rule_path)
            self.assertEqual(name, "Coding Style")
            self.assertEqual(content, rule_content)

    def test_load_rule_file_with_underscores(self):
        """Test that underscores in filenames are converted to spaces."""
        with tempfile.TemporaryDirectory() as tmpdir:
            rule_path = Path(tmpdir) / "git_workflow.md"
            rule_content = "# Git Workflow"
            rule_path.write_text(rule_content)

            name, content = _load_rule_file(rule_path)
            self.assertEqual(name, "Git Workflow")

    def test_load_rule_file_with_dashes(self):
        """Test that dashes in filenames are converted to spaces."""
        with tempfile.TemporaryDirectory() as tmpdir:
            rule_path = Path(tmpdir) / "error-handling.md"
            rule_content = "# Error Handling"
            rule_path.write_text(rule_content)

            name, content = _load_rule_file(rule_path)
            self.assertEqual(name, "Error Handling")

    def test_load_nonexistent_rule_file(self):
        """Test loading a nonexistent file returns empty strings."""
        name, content = _load_rule_file(Path("/nonexistent/file.md"))
        self.assertEqual(name, "")
        self.assertEqual(content, "")


class TestLoadAllRules(unittest.TestCase):
    """Tests for the load_all_rules function."""

    def test_load_rules_from_directory(self):
        """Test loading all rules from a directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            # Create some rule files
            (rules_dir / "coding-style.md").write_text("# Coding Style\nContent A")
            (rules_dir / "testing.md").write_text("# Testing\nContent B")
            (rules_dir / "security.md").write_text("# Security\nContent C")

            rules = load_all_rules(backend_dir)
            self.assertEqual(len(rules), 3)

            # Check rules are sorted alphabetically
            names = [r["name"] for r in rules]
            self.assertEqual(names, sorted(names))

    def test_load_rules_from_missing_directory(self):
        """Test that missing rules directory returns empty list."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            # Don't create rules directory
            rules = load_all_rules(backend_dir)
            self.assertEqual(rules, [])

    def test_load_rules_from_empty_directory(self):
        """Test that empty rules directory returns empty list."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            rules = load_all_rules(backend_dir)
            self.assertEqual(rules, [])

    def test_only_loads_markdown_files(self):
        """Test that only .md files are loaded."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            (rules_dir / "valid-rule.md").write_text("# Valid Rule")
            (rules_dir / "not-a-rule.txt").write_text("Not a rule")
            (rules_dir / "also-not.json").write_text('{"not": "rule"}')

            rules = load_all_rules(backend_dir)
            self.assertEqual(len(rules), 1)
            self.assertEqual(rules[0]["name"], "Valid Rule")

    def test_rule_includes_file_name(self):
        """Test that loaded rules include the file name."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            (rules_dir / "test-rule.md").write_text("# Test Rule")

            rules = load_all_rules(backend_dir)
            self.assertEqual(len(rules), 1)
            self.assertEqual(rules[0]["file"], "test-rule.md")

    def test_skips_empty_files(self):
        """Test that empty rule files are skipped."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            (rules_dir / "empty.md").write_text("")
            (rules_dir / "valid.md").write_text("# Valid Rule")

            rules = load_all_rules(backend_dir)
            self.assertEqual(len(rules), 1)
            self.assertEqual(rules[0]["name"], "Valid")


class TestGetRulesContentForPrompt(unittest.TestCase):
    """Tests for the get_rules_content_for_prompt function."""

    def test_empty_rules_returns_empty_string(self):
        """Test that no rules returns empty string."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            result = get_rules_content_for_prompt(backend_dir)
            self.assertEqual(result, "")

    def test_formats_rules_with_headers(self):
        """Test that rules are formatted with appropriate headers."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            (rules_dir / "coding-style.md").write_text("Follow the style guide.")

            result = get_rules_content_for_prompt(backend_dir)
            self.assertIn("## Coding Rules", result)
            self.assertIn("The following rules must ALWAYS be followed:", result)
            self.assertIn("### Coding Style", result)
            self.assertIn("Follow the style guide.", result)

    def test_formats_multiple_rules(self):
        """Test that multiple rules are formatted correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            (rules_dir / "a-rule.md").write_text("Rule A content")
            (rules_dir / "b-rule.md").write_text("Rule B content")

            result = get_rules_content_for_prompt(backend_dir)
            self.assertIn("### A Rule", result)
            self.assertIn("Rule A content", result)
            self.assertIn("### B Rule", result)
            self.assertIn("Rule B content", result)


class TestListAvailableRules(unittest.TestCase):
    """Tests for the list_available_rules function."""

    def test_empty_directory_returns_empty_list(self):
        """Test that empty rules directory returns empty list."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            result = list_available_rules(backend_dir)
            self.assertEqual(result, [])

    def test_returns_rule_metadata(self):
        """Test that rule metadata is returned correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            (rules_dir / "test-rule.md").write_text("# Test Rule\n\nThis is content.")

            result = list_available_rules(backend_dir)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["name"], "Test Rule")
            self.assertEqual(result[0]["file"], "test-rule.md")
            self.assertIn("content_preview", result[0])

    def test_truncates_long_content_preview(self):
        """Test that content preview is truncated for long content."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            long_content = "A" * 200  # 200 characters
            (rules_dir / "long-rule.md").write_text(long_content)

            result = list_available_rules(backend_dir)
            self.assertEqual(len(result), 1)
            self.assertEqual(len(result[0]["content_preview"]), 103)  # 100 + "..."
            self.assertTrue(result[0]["content_preview"].endswith("..."))

    def test_preserves_short_content_preview(self):
        """Test that short content is not truncated."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            rules_dir = backend_dir / "rules"
            rules_dir.mkdir()

            short_content = "Short content"
            (rules_dir / "short-rule.md").write_text(short_content)

            result = list_available_rules(backend_dir)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["content_preview"], short_content)
            self.assertFalse(result[0]["content_preview"].endswith("..."))


if __name__ == "__main__":
    unittest.main()
