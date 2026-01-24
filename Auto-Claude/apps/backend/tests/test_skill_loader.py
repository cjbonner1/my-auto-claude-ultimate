"""Unit tests for skill_loader.py.

Tests the skill loading system including:
- SkillContext and MatchedSkill dataclasses
- Skill rules loading from JSON configuration
- Agent type, file pattern, and keyword matching
- Context-based exclusions
- Priority ordering and max skills limiting
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from prompts_pkg.skill_loader import (
    MatchedSkill,
    SkillContext,
    _get_config_dir,
    _get_skills_dir,
    _is_excluded,
    _load_skill_content,
    _load_skill_rules,
    _matches_agent_type,
    _matches_file_patterns,
    _matches_keywords,
    get_skill_content_for_prompt,
    list_available_skills,
    load_skills_for_context,
)


class TestSkillContext(unittest.TestCase):
    """Tests for the SkillContext dataclass."""

    def test_default_values(self):
        """Test SkillContext has correct default values."""
        ctx = SkillContext()
        self.assertEqual(ctx.agent_type, "")
        self.assertEqual(ctx.file_paths, [])
        self.assertEqual(ctx.keywords, [])
        self.assertEqual(ctx.exclude_contexts, [])

    def test_with_values(self):
        """Test SkillContext with provided values."""
        ctx = SkillContext(
            agent_type="coder",
            file_paths=["src/main.py"],
            keywords=["python"],
            exclude_contexts=["qa"],
        )
        self.assertEqual(ctx.agent_type, "coder")
        self.assertEqual(ctx.file_paths, ["src/main.py"])
        self.assertEqual(ctx.keywords, ["python"])
        self.assertEqual(ctx.exclude_contexts, ["qa"])


class TestMatchedSkill(unittest.TestCase):
    """Tests for the MatchedSkill dataclass."""

    def test_default_values(self):
        """Test MatchedSkill has correct default values."""
        skill = MatchedSkill(
            id="test-skill",
            name="Test Skill",
            content="Test content",
            priority=10,
        )
        self.assertEqual(skill.id, "test-skill")
        self.assertEqual(skill.name, "Test Skill")
        self.assertEqual(skill.content, "Test content")
        self.assertEqual(skill.priority, 10)
        self.assertEqual(skill.match_reasons, [])

    def test_with_match_reasons(self):
        """Test MatchedSkill with match reasons."""
        skill = MatchedSkill(
            id="test-skill",
            name="Test Skill",
            content="Test content",
            priority=10,
            match_reasons=["agent_type: coder", "keywords: python"],
        )
        self.assertEqual(skill.match_reasons, ["agent_type: coder", "keywords: python"])


class TestDirectoryHelpers(unittest.TestCase):
    """Tests for directory path helper functions."""

    def test_get_skills_dir_default(self):
        """Test _get_skills_dir returns correct default path."""
        skills_dir = _get_skills_dir()
        self.assertEqual(skills_dir.name, "skills")
        self.assertEqual(skills_dir.parent.name, "backend")

    def test_get_skills_dir_custom(self):
        """Test _get_skills_dir with custom backend_dir."""
        custom_dir = Path("/custom/backend")
        skills_dir = _get_skills_dir(custom_dir)
        self.assertEqual(skills_dir, Path("/custom/backend/skills"))

    def test_get_config_dir_default(self):
        """Test _get_config_dir returns correct default path."""
        config_dir = _get_config_dir()
        self.assertEqual(config_dir.name, "config")
        self.assertEqual(config_dir.parent.name, "backend")

    def test_get_config_dir_custom(self):
        """Test _get_config_dir with custom backend_dir."""
        custom_dir = Path("/custom/backend")
        config_dir = _get_config_dir(custom_dir)
        self.assertEqual(config_dir, Path("/custom/backend/config"))


class TestMatchesAgentType(unittest.TestCase):
    """Tests for the _matches_agent_type function."""

    def test_no_agent_types_defined(self):
        """Test that empty agent_types matches all agents."""
        rules = {}
        self.assertTrue(_matches_agent_type(rules, "coder"))
        self.assertTrue(_matches_agent_type(rules, "qa"))

    def test_empty_agent_types_list(self):
        """Test that empty agent_types list matches all agents."""
        rules = {"agent_types": []}
        self.assertTrue(_matches_agent_type(rules, "coder"))

    def test_matching_agent_type(self):
        """Test that matching agent type returns True."""
        rules = {"agent_types": ["coder", "qa"]}
        self.assertTrue(_matches_agent_type(rules, "coder"))
        self.assertTrue(_matches_agent_type(rules, "qa"))

    def test_non_matching_agent_type(self):
        """Test that non-matching agent type returns False."""
        rules = {"agent_types": ["coder"]}
        self.assertFalse(_matches_agent_type(rules, "architect"))

    def test_case_insensitive_match(self):
        """Test that agent type matching is case-insensitive."""
        rules = {"agent_types": ["Coder", "QA"]}
        self.assertTrue(_matches_agent_type(rules, "coder"))
        self.assertTrue(_matches_agent_type(rules, "CODER"))
        self.assertTrue(_matches_agent_type(rules, "qa"))


class TestMatchesFilePatterns(unittest.TestCase):
    """Tests for the _matches_file_patterns function."""

    def test_no_patterns_defined(self):
        """Test that no patterns means no file-based matching."""
        rules = {}
        result = _matches_file_patterns(rules, ["src/main.py"])
        self.assertEqual(result, [])

    def test_empty_patterns_list(self):
        """Test that empty patterns list means no file-based matching."""
        rules = {"file_patterns": []}
        result = _matches_file_patterns(rules, ["src/main.py"])
        self.assertEqual(result, [])

    def test_matching_file_pattern(self):
        """Test that matching file pattern returns matched files."""
        rules = {"file_patterns": ["*.py"]}
        result = _matches_file_patterns(rules, ["src/main.py", "test.js"])
        self.assertEqual(result, ["src/main.py"])

    def test_glob_pattern_matching(self):
        """Test glob pattern matching with paths."""
        rules = {"file_patterns": ["src/*.py", "*.tsx"]}
        result = _matches_file_patterns(
            rules, ["src/main.py", "components/Button.tsx", "test.js"]
        )
        self.assertIn("src/main.py", result)
        self.assertIn("components/Button.tsx", result)
        self.assertNotIn("test.js", result)

    def test_filename_only_matching(self):
        """Test that patterns can match just the filename."""
        rules = {"file_patterns": ["*.py"]}
        result = _matches_file_patterns(rules, ["deep/nested/path/main.py"])
        self.assertIn("deep/nested/path/main.py", result)


class TestMatchesKeywords(unittest.TestCase):
    """Tests for the _matches_keywords function."""

    def test_no_keywords_defined(self):
        """Test that no keywords means no keyword-based matching."""
        rules = {}
        result = _matches_keywords(rules, ["python"])
        self.assertEqual(result, [])

    def test_empty_keywords_list(self):
        """Test that empty keywords list means no matching."""
        rules = {"keywords": []}
        result = _matches_keywords(rules, ["python"])
        self.assertEqual(result, [])

    def test_matching_keyword(self):
        """Test that matching keyword returns matched keywords."""
        rules = {"keywords": ["python", "react"]}
        result = _matches_keywords(rules, ["python", "javascript"])
        self.assertEqual(result, ["python"])

    def test_partial_match(self):
        """Test partial keyword matching."""
        rules = {"keywords": ["react"]}
        result = _matches_keywords(rules, ["reactjs"], partial_match=True)
        self.assertEqual(result, ["reactjs"])

    def test_no_partial_match(self):
        """Test exact keyword matching when partial_match=False."""
        rules = {"keywords": ["react"]}
        result = _matches_keywords(rules, ["reactjs"], partial_match=False)
        self.assertEqual(result, [])

    def test_case_insensitive(self):
        """Test case-insensitive keyword matching."""
        rules = {"keywords": ["Python"]}
        result = _matches_keywords(rules, ["PYTHON"], case_sensitive=False)
        self.assertEqual(result, ["PYTHON"])

    def test_case_sensitive(self):
        """Test case-sensitive keyword matching."""
        rules = {"keywords": ["Python"]}
        result = _matches_keywords(rules, ["python"], case_sensitive=True)
        self.assertEqual(result, [])


class TestIsExcluded(unittest.TestCase):
    """Tests for the _is_excluded function."""

    def test_no_exclusions(self):
        """Test that no exclusions means skill is not excluded."""
        rules = {}
        self.assertFalse(_is_excluded(rules, ["qa"]))

    def test_empty_exclusions(self):
        """Test that empty exclusions means skill is not excluded."""
        rules = {"exclude_contexts": []}
        self.assertFalse(_is_excluded(rules, ["qa"]))

    def test_matching_exclusion(self):
        """Test that matching context excludes the skill."""
        rules = {"exclude_contexts": ["qa", "test"]}
        self.assertTrue(_is_excluded(rules, ["qa"]))
        self.assertTrue(_is_excluded(rules, ["test"]))

    def test_no_matching_exclusion(self):
        """Test that non-matching context does not exclude."""
        rules = {"exclude_contexts": ["qa"]}
        self.assertFalse(_is_excluded(rules, ["production"]))


class TestLoadSkillRules(unittest.TestCase):
    """Tests for the _load_skill_rules function."""

    def test_load_valid_config(self):
        """Test loading a valid skill_rules.json configuration."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "global_settings": {"max_skills_per_context": 3},
                "skills": [{"id": "test", "name": "Test Skill"}],
            }
            config_path = config_dir / "skill_rules.json"
            config_path.write_text(json.dumps(config))

            result = _load_skill_rules(backend_dir)
            self.assertEqual(result, config)

    def test_load_missing_config(self):
        """Test that missing config returns empty dict."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            result = _load_skill_rules(backend_dir)
            self.assertEqual(result, {})

    def test_load_invalid_json(self):
        """Test that invalid JSON returns empty dict."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config_path = config_dir / "skill_rules.json"
            config_path.write_text("invalid json")

            result = _load_skill_rules(backend_dir)
            self.assertEqual(result, {})


class TestLoadSkillContent(unittest.TestCase):
    """Tests for the _load_skill_content function."""

    def test_load_existing_skill(self):
        """Test loading an existing skill file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            skills_dir = backend_dir / "skills"
            skills_dir.mkdir()

            skill_content = "# Test Skill\nThis is a test."
            skill_path = skills_dir / "test-skill.md"
            skill_path.write_text(skill_content)

            result = _load_skill_content("test-skill.md", backend_dir)
            self.assertEqual(result, skill_content)

    def test_load_missing_skill(self):
        """Test that missing skill file returns empty string."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            result = _load_skill_content("nonexistent.md", backend_dir)
            self.assertEqual(result, "")


class TestLoadSkillsForContext(unittest.TestCase):
    """Tests for the load_skills_for_context function."""

    def test_empty_config_returns_empty_list(self):
        """Test that empty config returns no skills."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            result = load_skills_for_context(backend_dir=backend_dir)
            self.assertEqual(result, [])

    def test_loads_matching_skills(self):
        """Test that matching skills are loaded and returned."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()
            skills_dir = backend_dir / "skills"
            skills_dir.mkdir()

            # Create skill content
            skill_content = "# Python Best Practices"
            (skills_dir / "python.md").write_text(skill_content)

            # Create config
            config = {
                "global_settings": {"max_skills_per_context": 5},
                "skills": [
                    {
                        "id": "python-skill",
                        "name": "Python Skill",
                        "file": "python.md",
                        "enabled": True,
                        "priority": 10,
                        "rules": {"keywords": ["python"]},
                    }
                ],
            }
            (config_dir / "skill_rules.json").write_text(json.dumps(config))

            result = load_skills_for_context(keywords=["python"], backend_dir=backend_dir)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0].id, "python-skill")
            self.assertEqual(result[0].content, skill_content)

    def test_respects_max_skills(self):
        """Test that max_skills_per_context is respected."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()
            skills_dir = backend_dir / "skills"
            skills_dir.mkdir()

            # Create multiple skill files
            for i in range(5):
                (skills_dir / f"skill{i}.md").write_text(f"# Skill {i}")

            # Create config with max_skills=2
            config = {
                "global_settings": {"max_skills_per_context": 2},
                "skills": [
                    {
                        "id": f"skill-{i}",
                        "name": f"Skill {i}",
                        "file": f"skill{i}.md",
                        "enabled": True,
                        "priority": i,
                        "rules": {"keywords": ["test"]},
                    }
                    for i in range(5)
                ],
            }
            (config_dir / "skill_rules.json").write_text(json.dumps(config))

            result = load_skills_for_context(keywords=["test"], backend_dir=backend_dir)
            self.assertEqual(len(result), 2)
            # Should be highest priority first
            self.assertGreaterEqual(result[0].priority, result[1].priority)

    def test_skill_context_parameter(self):
        """Test using SkillContext parameter."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()
            skills_dir = backend_dir / "skills"
            skills_dir.mkdir()

            (skills_dir / "coder.md").write_text("# Coder Skill")

            config = {
                "global_settings": {},
                "skills": [
                    {
                        "id": "coder-skill",
                        "name": "Coder Skill",
                        "file": "coder.md",
                        "enabled": True,
                        "priority": 10,
                        "rules": {"agent_types": ["coder"]},
                    }
                ],
            }
            (config_dir / "skill_rules.json").write_text(json.dumps(config))

            context = SkillContext(agent_type="coder")
            result = load_skills_for_context(context=context, backend_dir=backend_dir)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0].id, "coder-skill")

    def test_disabled_skill_not_loaded(self):
        """Test that disabled skills are not loaded."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()
            skills_dir = backend_dir / "skills"
            skills_dir.mkdir()

            (skills_dir / "disabled.md").write_text("# Disabled Skill")

            config = {
                "global_settings": {},
                "skills": [
                    {
                        "id": "disabled-skill",
                        "name": "Disabled Skill",
                        "file": "disabled.md",
                        "enabled": False,
                        "priority": 10,
                        "rules": {"keywords": ["test"]},
                    }
                ],
            }
            (config_dir / "skill_rules.json").write_text(json.dumps(config))

            result = load_skills_for_context(keywords=["test"], backend_dir=backend_dir)
            self.assertEqual(len(result), 0)


class TestGetSkillContentForPrompt(unittest.TestCase):
    """Tests for the get_skill_content_for_prompt function."""

    def test_returns_empty_string_when_no_skills(self):
        """Test that no matching skills returns empty string."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            result = get_skill_content_for_prompt(backend_dir=backend_dir)
            self.assertEqual(result, "")

    def test_formats_skills_correctly(self):
        """Test that skills are formatted with headers."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()
            skills_dir = backend_dir / "skills"
            skills_dir.mkdir()

            (skills_dir / "test.md").write_text("Test content here")

            config = {
                "global_settings": {},
                "skills": [
                    {
                        "id": "test",
                        "name": "Test Skill",
                        "file": "test.md",
                        "enabled": True,
                        "priority": 10,
                        "rules": {"keywords": ["test"]},
                    }
                ],
            }
            (config_dir / "skill_rules.json").write_text(json.dumps(config))

            result = get_skill_content_for_prompt(keywords=["test"], backend_dir=backend_dir)
            self.assertIn("## Contextual Skills", result)
            self.assertIn("### Test Skill", result)
            self.assertIn("Test content here", result)


class TestListAvailableSkills(unittest.TestCase):
    """Tests for the list_available_skills function."""

    def test_empty_config_returns_empty_list(self):
        """Test that empty config returns empty list."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            result = list_available_skills(backend_dir)
            self.assertEqual(result, [])

    def test_returns_skill_metadata(self):
        """Test that skill metadata is returned correctly."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "skills": [
                    {
                        "id": "test-skill",
                        "name": "Test Skill",
                        "description": "A test skill",
                        "enabled": True,
                        "priority": 10,
                        "file": "test.md",
                    }
                ]
            }
            (config_dir / "skill_rules.json").write_text(json.dumps(config))

            result = list_available_skills(backend_dir)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["id"], "test-skill")
            self.assertEqual(result[0]["name"], "Test Skill")
            self.assertEqual(result[0]["description"], "A test skill")
            self.assertTrue(result[0]["enabled"])
            self.assertEqual(result[0]["priority"], 10)
            self.assertEqual(result[0]["file"], "test.md")


if __name__ == "__main__":
    unittest.main()
