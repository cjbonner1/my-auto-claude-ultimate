"""Unit tests for hook_runner.py.

Tests the hook execution system including:
- HookType and HookAction enums
- HookConfig and HookResult dataclasses
- HookMatcher matching logic
- HookRunner execution
- Configuration loading
- Timeout handling
"""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from services.hook_runner import (
    HookAction,
    HookConfig,
    HookMatcher,
    HookResult,
    HookRunner,
    HookType,
    SimpleHookContext,
    _get_config_dir,
    _load_hooks_config,
    _parse_hook_config,
    list_configured_hooks,
)


def run_async(coro):
    """Helper to run async functions in sync tests."""
    return asyncio.get_event_loop().run_until_complete(coro)


class TestHookType(unittest.TestCase):
    """Tests for the HookType enum."""

    def test_hook_type_values(self):
        """Test HookType enum values."""
        self.assertEqual(HookType.PRE_TOOL_USE.value, "PreToolUse")
        self.assertEqual(HookType.POST_TOOL_USE.value, "PostToolUse")
        self.assertEqual(HookType.STOP.value, "Stop")


class TestHookAction(unittest.TestCase):
    """Tests for the HookAction enum."""

    def test_hook_action_values(self):
        """Test HookAction enum values."""
        self.assertEqual(HookAction.ALLOW.value, "allow")
        self.assertEqual(HookAction.BLOCK.value, "block")
        self.assertEqual(HookAction.LOG.value, "log")
        self.assertEqual(HookAction.LOG_WARNING.value, "log_warning")
        self.assertEqual(HookAction.MODIFY.value, "modify")


class TestSimpleHookContext(unittest.TestCase):
    """Tests for SimpleHookContext dataclass."""

    def test_default_values(self):
        """Test SimpleHookContext default values."""
        ctx = SimpleHookContext()
        self.assertIsNone(ctx.signal)
        self.assertEqual(ctx.session_data, {})

    def test_with_values(self):
        """Test SimpleHookContext with custom values."""
        ctx = SimpleHookContext(signal="abort", session_data={"key": "value"})
        self.assertEqual(ctx.signal, "abort")
        self.assertEqual(ctx.session_data, {"key": "value"})


class TestHookConfig(unittest.TestCase):
    """Tests for HookConfig dataclass."""

    def test_default_values(self):
        """Test HookConfig default values."""
        config = HookConfig(id="test", name="Test Hook")
        self.assertEqual(config.id, "test")
        self.assertEqual(config.name, "Test Hook")
        self.assertEqual(config.description, "")
        self.assertTrue(config.enabled)
        self.assertEqual(config.priority, 0)
        self.assertEqual(config.handler, "")
        self.assertEqual(config.timeout_ms, 30000)
        self.assertEqual(config.match_rules, {})
        self.assertEqual(config.action, HookAction.ALLOW)
        self.assertEqual(config.block_message, "")
        self.assertEqual(config.warning_message, "")


class TestHookResult(unittest.TestCase):
    """Tests for HookResult dataclass."""

    def test_default_values(self):
        """Test HookResult default values."""
        result = HookResult(hook_id="test")
        self.assertEqual(result.hook_id, "test")
        self.assertTrue(result.success)
        self.assertEqual(result.action, HookAction.ALLOW)
        self.assertIsNone(result.modified_data)
        self.assertEqual(result.message, "")
        self.assertEqual(result.execution_time_ms, 0.0)
        self.assertEqual(result.error, "")


class TestParseHookConfig(unittest.TestCase):
    """Tests for the _parse_hook_config function."""

    def test_parse_minimal_config(self):
        """Test parsing minimal hook config."""
        data = {"id": "test", "name": "Test Hook"}
        config = _parse_hook_config(data)
        self.assertEqual(config.id, "test")
        self.assertEqual(config.name, "Test Hook")
        self.assertEqual(config.action, HookAction.ALLOW)

    def test_parse_full_config(self):
        """Test parsing full hook config."""
        data = {
            "id": "blocker",
            "name": "Blocker Hook",
            "description": "Blocks dangerous commands",
            "enabled": False,
            "priority": 100,
            "handler": "handlers.block",
            "timeout_ms": 5000,
            "match_rules": {"tool_names": ["Bash"]},
            "action": "block",
            "block_message": "Command blocked",
            "warning_message": "Warning message",
        }
        config = _parse_hook_config(data)
        self.assertEqual(config.id, "blocker")
        self.assertEqual(config.name, "Blocker Hook")
        self.assertEqual(config.description, "Blocks dangerous commands")
        self.assertFalse(config.enabled)
        self.assertEqual(config.priority, 100)
        self.assertEqual(config.handler, "handlers.block")
        self.assertEqual(config.timeout_ms, 5000)
        self.assertEqual(config.match_rules, {"tool_names": ["Bash"]})
        self.assertEqual(config.action, HookAction.BLOCK)
        self.assertEqual(config.block_message, "Command blocked")

    def test_parse_invalid_action(self):
        """Test that invalid action defaults to ALLOW."""
        data = {"id": "test", "name": "Test", "action": "invalid"}
        config = _parse_hook_config(data)
        self.assertEqual(config.action, HookAction.ALLOW)


class TestHookMatcher(unittest.TestCase):
    """Tests for the HookMatcher class."""

    def test_matches_tool_name_no_restriction(self):
        """Test that empty tool_names matches all tools."""
        self.assertTrue(HookMatcher.matches_tool_name({}, "Bash"))
        self.assertTrue(HookMatcher.matches_tool_name({"tool_names": []}, "Bash"))

    def test_matches_tool_name_wildcard(self):
        """Test that wildcard matches all tools."""
        rules = {"tool_names": ["*"]}
        self.assertTrue(HookMatcher.matches_tool_name(rules, "Bash"))
        self.assertTrue(HookMatcher.matches_tool_name(rules, "Edit"))

    def test_matches_tool_name_specific(self):
        """Test matching specific tool names."""
        rules = {"tool_names": ["Bash", "Write"]}
        self.assertTrue(HookMatcher.matches_tool_name(rules, "Bash"))
        self.assertTrue(HookMatcher.matches_tool_name(rules, "Write"))
        self.assertFalse(HookMatcher.matches_tool_name(rules, "Edit"))

    def test_matches_tool_name_none(self):
        """Test matching when tool_name is None."""
        rules = {"tool_names": ["Bash"]}
        self.assertFalse(HookMatcher.matches_tool_name(rules, None))

    def test_matches_command_patterns_no_patterns(self):
        """Test that no patterns always matches."""
        rules = {}
        self.assertTrue(HookMatcher.matches_command_patterns(rules, {"command": "ls"}))

    def test_matches_command_patterns_with_match(self):
        """Test matching command patterns."""
        rules = {"command_patterns": ["rm -rf", "sudo"]}
        self.assertTrue(HookMatcher.matches_command_patterns(rules, {"command": "rm -rf /tmp"}))
        self.assertTrue(HookMatcher.matches_command_patterns(rules, {"command": "sudo apt install"}))
        self.assertFalse(HookMatcher.matches_command_patterns(rules, {"command": "ls -la"}))

    def test_matches_command_patterns_no_command(self):
        """Test matching when no command in input."""
        rules = {"command_patterns": ["rm"]}
        self.assertFalse(HookMatcher.matches_command_patterns(rules, {"file_path": "/test"}))

    def test_matches_file_patterns_no_patterns(self):
        """Test that no patterns always matches."""
        rules = {}
        self.assertTrue(HookMatcher.matches_file_patterns(rules, {"file_path": "/test.py"}))

    def test_matches_file_patterns_with_match(self):
        """Test matching file patterns."""
        rules = {"file_patterns": ["*.env", "*.secret"]}
        self.assertTrue(HookMatcher.matches_file_patterns(rules, {"file_path": ".env"}))
        self.assertTrue(HookMatcher.matches_file_patterns(rules, {"file_path": "config.secret"}))
        self.assertFalse(HookMatcher.matches_file_patterns(rules, {"file_path": "main.py"}))

    def test_matches_file_patterns_nested_path(self):
        """Test matching file patterns with nested paths."""
        rules = {"file_patterns": ["*.py"]}
        self.assertTrue(HookMatcher.matches_file_patterns(rules, {"file_path": "src/deep/main.py"}))

    def test_matches_error_condition_not_required(self):
        """Test that non-error-only hooks always match."""
        rules = {}
        self.assertTrue(HookMatcher.matches_error_condition(rules, {"content": "success"}))

    def test_matches_error_condition_on_error_only(self):
        """Test on_error_only matching."""
        rules = {"on_error_only": True}
        self.assertTrue(HookMatcher.matches_error_condition(rules, {"error": True}))
        self.assertTrue(HookMatcher.matches_error_condition(rules, {"is_error": True}))
        self.assertTrue(HookMatcher.matches_error_condition(rules, {"content": "error occurred"}))
        self.assertFalse(HookMatcher.matches_error_condition(rules, {"content": "success"}))

    def test_should_run_hook_disabled(self):
        """Test that disabled hooks don't run."""
        hook = HookConfig(id="test", name="Test", enabled=False)
        self.assertFalse(HookMatcher.should_run_hook(hook, "Bash", {}))

    def test_should_run_hook_enabled_no_restrictions(self):
        """Test that enabled hooks with no restrictions run."""
        hook = HookConfig(id="test", name="Test", enabled=True)
        self.assertTrue(HookMatcher.should_run_hook(hook, "Bash", {}))

    def test_should_run_hook_tool_mismatch(self):
        """Test that hooks don't run when tool doesn't match."""
        hook = HookConfig(
            id="test",
            name="Test",
            enabled=True,
            match_rules={"tool_names": ["Edit"]},
        )
        self.assertFalse(HookMatcher.should_run_hook(hook, "Bash", {}))

    def test_should_run_hook_match_type_any(self):
        """Test match_type='any' behavior."""
        hook = HookConfig(
            id="test",
            name="Test",
            enabled=True,
            match_rules={
                "match_type": "any",
                "tool_names": ["Bash"],
                "command_patterns": ["rm"],
                "file_patterns": ["*.py"],
            },
        )
        # Tool matches, command doesn't, file doesn't - should still not match
        self.assertFalse(HookMatcher.should_run_hook(hook, "Bash", {"command": "ls"}))
        # Tool matches, command matches
        self.assertTrue(HookMatcher.should_run_hook(hook, "Bash", {"command": "rm file"}))

    def test_should_run_hook_match_type_all(self):
        """Test match_type='all' behavior."""
        hook = HookConfig(
            id="test",
            name="Test",
            enabled=True,
            match_rules={
                "match_type": "all",
                "tool_names": ["Bash"],
                "command_patterns": ["rm"],
            },
        )
        # Tool matches but command doesn't
        self.assertFalse(HookMatcher.should_run_hook(hook, "Bash", {"command": "ls"}))
        # Both match
        self.assertTrue(HookMatcher.should_run_hook(hook, "Bash", {"command": "rm file"}))


class TestHookRunner(unittest.TestCase):
    """Tests for the HookRunner class."""

    def test_initialization(self):
        """Test HookRunner initialization."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            runner = HookRunner(backend_dir=backend_dir)
            self.assertEqual(runner._backend_dir, backend_dir)
            self.assertIsNone(runner._execution_context)

    def test_initialization_with_context(self):
        """Test HookRunner initialization with execution context."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "hooks": {
                    "PreToolUse": [
                        {"id": "test", "name": "Test", "enabled": True}
                    ]
                },
                "contexts": {
                    "yolo_mode": {"disabled_hooks": ["test"]}
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir, execution_context="yolo_mode")
            # The hook should be disabled due to context
            self.assertEqual(len(runner.get_hooks(HookType.PRE_TOOL_USE)), 0)

    def test_global_settings(self):
        """Test global settings properties."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "global_settings": {
                    "default_timeout_ms": 5000,
                    "continue_on_error": False,
                    "log_hook_execution": True,
                },
                "hooks": {},
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir)
            self.assertEqual(runner.default_timeout_ms, 5000)
            self.assertFalse(runner.continue_on_error)
            self.assertTrue(runner.log_hook_execution)

    def test_register_handler(self):
        """Test registering custom handler."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            runner = HookRunner(backend_dir=backend_dir)

            async def custom_handler(data, tool_name, ctx):
                return data

            runner.register_handler("custom.handler", custom_handler)
            self.assertIn("custom.handler", runner._custom_handlers)

    def test_get_hooks(self):
        """Test getting hooks by type."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "hooks": {
                    "PreToolUse": [
                        {"id": "pre1", "name": "Pre 1"},
                        {"id": "pre2", "name": "Pre 2"},
                    ],
                    "PostToolUse": [{"id": "post1", "name": "Post 1"}],
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir)
            pre_hooks = runner.get_hooks(HookType.PRE_TOOL_USE)
            post_hooks = runner.get_hooks(HookType.POST_TOOL_USE)
            stop_hooks = runner.get_hooks(HookType.STOP)

            self.assertEqual(len(pre_hooks), 2)
            self.assertEqual(len(post_hooks), 1)
            self.assertEqual(len(stop_hooks), 0)

    def test_hooks_sorted_by_priority(self):
        """Test that hooks are sorted by priority (highest first)."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "hooks": {
                    "PreToolUse": [
                        {"id": "low", "name": "Low", "priority": 1},
                        {"id": "high", "name": "High", "priority": 100},
                        {"id": "med", "name": "Med", "priority": 50},
                    ],
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir)
            hooks = runner.get_hooks(HookType.PRE_TOOL_USE)
            self.assertEqual(hooks[0].id, "high")
            self.assertEqual(hooks[1].id, "med")
            self.assertEqual(hooks[2].id, "low")

    def test_run_pre_tool_use_hooks_allow(self):
        """Test running pre-tool hooks that allow execution."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            runner = HookRunner(backend_dir=backend_dir)

            result = run_async(runner.run_pre_tool_use_hooks("Bash", {"command": "ls"}))
            self.assertTrue(result.success)
            self.assertEqual(result.action, HookAction.ALLOW)

    def test_run_pre_tool_use_hooks_block(self):
        """Test running pre-tool hooks that block execution."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "hooks": {
                    "PreToolUse": [
                        {
                            "id": "blocker",
                            "name": "Blocker",
                            "enabled": True,
                            "action": "block",
                            "block_message": "Blocked!",
                            "match_rules": {"tool_names": ["Bash"]},
                        }
                    ],
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir)
            result = run_async(runner.run_pre_tool_use_hooks("Bash", {"command": "ls"}))
            self.assertEqual(result.action, HookAction.BLOCK)
            self.assertEqual(result.message, "Blocked!")

    def test_run_pre_tool_use_hooks_with_custom_handler(self):
        """Test running pre-tool hooks with custom handler."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "hooks": {
                    "PreToolUse": [
                        {
                            "id": "modifier",
                            "name": "Modifier",
                            "enabled": True,
                            "handler": "custom.modify",
                            "match_rules": {"tool_names": ["Bash"]},
                        }
                    ],
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir)

            async def modify_handler(data, tool_name, ctx):
                data["modified"] = True
                return data

            runner.register_handler("custom.modify", modify_handler)

            result = run_async(runner.run_pre_tool_use_hooks("Bash", {"command": "ls"}))
            self.assertTrue(result.success)
            self.assertTrue(result.modified_data.get("modified"))

    def test_run_post_tool_use_hooks(self):
        """Test running post-tool hooks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            runner = HookRunner(backend_dir=backend_dir)

            result = run_async(runner.run_post_tool_use_hooks(
                "Bash", {"command": "ls"}, {"output": "file.txt"}
            ))
            self.assertTrue(result.success)
            self.assertEqual(result.action, HookAction.ALLOW)

    def test_run_stop_hooks(self):
        """Test running stop hooks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "hooks": {
                    "Stop": [
                        {"id": "cleanup", "name": "Cleanup", "enabled": True}
                    ],
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir)
            results = run_async(runner.run_stop_hooks({"session_id": "test"}))
            self.assertEqual(len(results), 1)
            self.assertTrue(results[0].success)

    def test_hook_timeout(self):
        """Test that hook timeouts are handled."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "hooks": {
                    "PreToolUse": [
                        {
                            "id": "slow",
                            "name": "Slow Hook",
                            "enabled": True,
                            "handler": "custom.slow",
                            "timeout_ms": 100,  # Very short timeout
                            "match_rules": {"tool_names": ["Bash"]},
                        }
                    ],
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir)

            async def slow_handler(data, tool_name, ctx):
                await asyncio.sleep(1)  # Sleep longer than timeout
                return data

            runner.register_handler("custom.slow", slow_handler)

            result = run_async(runner.run_pre_tool_use_hooks("Bash", {"command": "ls"}))
            # Should allow on timeout (fail-open)
            self.assertEqual(result.action, HookAction.ALLOW)

    def test_get_hook_status(self):
        """Test getting hook status."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "global_settings": {"enabled": True},
                "hooks": {
                    "PreToolUse": [{"id": "pre", "name": "Pre"}],
                    "PostToolUse": [{"id": "post", "name": "Post"}],
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            runner = HookRunner(backend_dir=backend_dir)
            status = runner.get_hook_status()

            self.assertTrue(status["enabled"])
            self.assertEqual(status["hooks"]["pre_tool_use"], 1)
            self.assertEqual(status["hooks"]["post_tool_use"], 1)
            self.assertEqual(status["hooks"]["stop"], 0)


class TestListConfiguredHooks(unittest.TestCase):
    """Tests for the list_configured_hooks function."""

    def test_empty_config(self):
        """Test listing hooks with empty config."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            result = list_configured_hooks(backend_dir)
            self.assertEqual(result, [])

    def test_lists_all_hooks(self):
        """Test listing all configured hooks."""
        with tempfile.TemporaryDirectory() as tmpdir:
            backend_dir = Path(tmpdir)
            config_dir = backend_dir / "config"
            config_dir.mkdir()

            config = {
                "hooks": {
                    "PreToolUse": [
                        {
                            "id": "pre1",
                            "name": "Pre Hook",
                            "description": "A pre hook",
                            "enabled": True,
                            "priority": 10,
                            "action": "block",
                        }
                    ],
                    "PostToolUse": [
                        {
                            "id": "post1",
                            "name": "Post Hook",
                            "enabled": False,
                            "priority": 5,
                            "action": "log",
                        }
                    ],
                },
            }
            (config_dir / "hooks.json").write_text(json.dumps(config))

            result = list_configured_hooks(backend_dir)
            self.assertEqual(len(result), 2)

            pre_hook = next(h for h in result if h["type"] == "PreToolUse")
            self.assertEqual(pre_hook["id"], "pre1")
            self.assertEqual(pre_hook["name"], "Pre Hook")
            self.assertTrue(pre_hook["enabled"])
            self.assertEqual(pre_hook["action"], "block")

            post_hook = next(h for h in result if h["type"] == "PostToolUse")
            self.assertEqual(post_hook["id"], "post1")
            self.assertFalse(post_hook["enabled"])


if __name__ == "__main__":
    unittest.main()
