"""
Token Usage Tracking and Context Capacity Monitoring
====================================================

Monitors token consumption per subtask and projects context capacity.
Prevents context exhaustion by warning at 80% threshold and pausing before limit.

Key Features:
- Per-subtask token tracking
- Rolling average calculation (last 20 subtasks)
- Context capacity projection
- 80% threshold warning
- Graceful pause before context limit
"""

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional


@dataclass
class SubtaskTokenUsage:
    """Token usage data for a single subtask."""

    subtask_id: str
    tokens: int
    timestamp: str


@dataclass
class CapacityCheck:
    """Result of context capacity check."""

    can_complete_next: bool
    current_tokens: int
    projected_tokens: int
    utilization_percent: float
    warning: Optional[str] = None


class ContextMonitor:
    """
    Monitors token usage and projects context capacity.

    Responsibilities:
    - Track token consumption per subtask
    - Calculate rolling average over last 20 subtasks
    - Project future usage based on remaining subtasks
    - Warn at 80% utilization threshold
    - Prevent context exhaustion with graceful pause

    Usage:
        monitor = ContextMonitor(spec_dir)

        # After subtask completion
        monitor.record_subtask_tokens("subtask-1", 15000)

        # Before starting next subtask
        result = monitor.check_context_capacity(
            current_tokens=150000,
            subtasks_remaining=10
        )
        if not result.can_complete_next:
            print(f"Warning: {result.warning}")
            # Pause gracefully
    """

    # Default context limits
    DEFAULT_CONTEXT_LIMIT = 200000  # Claude's context window
    DEFAULT_TOKENS_PER_SUBTASK = 20000  # Conservative default until we have data
    WARNING_THRESHOLD = 0.80  # Warn at 80% utilization
    ROLLING_WINDOW_SIZE = 20  # Calculate average over last 20 subtasks

    def __init__(self, spec_dir: Path, context_limit: int = DEFAULT_CONTEXT_LIMIT):
        """
        Initialize context monitor.

        Args:
            spec_dir: Spec directory containing memory/
            context_limit: Maximum token context window (default: 200000)
        """
        self.spec_dir = spec_dir
        self.context_limit = context_limit
        self.memory_dir = spec_dir / "memory"
        self.token_history_file = self.memory_dir / "token_history.json"

        # Ensure memory directory exists
        self.memory_dir.mkdir(parents=True, exist_ok=True)

        # Initialize token history file if it doesn't exist
        if not self.token_history_file.exists():
            self._init_token_history()

    def _init_token_history(self) -> None:
        """Initialize the token history file."""
        initial_data = {
            "subtasks": [],
            "rolling_average": None,
            "metadata": {
                "created_at": datetime.now().isoformat(),
                "last_updated": datetime.now().isoformat(),
            },
        }
        self._write_token_history(initial_data)

    def _load_token_history(self) -> dict:
        """Load token history from JSON file."""
        try:
            with open(self.token_history_file, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            # If file is corrupted, reinitialize
            self._init_token_history()
            with open(self.token_history_file, encoding="utf-8") as f:
                return json.load(f)

    def _write_token_history(self, data: dict) -> None:
        """
        Write token history to JSON file using atomic write pattern.

        Uses temp file + replace for atomic writes to prevent corruption.
        """
        data["metadata"]["last_updated"] = datetime.now().isoformat()

        # Atomic write: write to temp file, then replace
        temp_file = self.token_history_file.with_suffix(".tmp")
        with open(temp_file, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

        # Atomic replace (POSIX systems)
        temp_file.replace(self.token_history_file)

    def record_subtask_tokens(self, subtask_id: str, tokens: int) -> None:
        """
        Record token usage for a completed subtask.

        Automatically calculates rolling average over last 20 subtasks.

        Args:
            subtask_id: ID of the subtask
            tokens: Number of tokens consumed
        """
        history = self._load_token_history()

        # Add new entry
        entry = {
            "id": subtask_id,
            "tokens": tokens,
            "timestamp": datetime.now().isoformat(),
        }
        history["subtasks"].append(entry)

        # Calculate rolling average over last N subtasks
        recent_subtasks = history["subtasks"][-self.ROLLING_WINDOW_SIZE :]
        if recent_subtasks:
            total_tokens = sum(s["tokens"] for s in recent_subtasks)
            history["rolling_average"] = total_tokens / len(recent_subtasks)
        else:
            history["rolling_average"] = None

        self._write_token_history(history)

    def get_rolling_average(self) -> int:
        """
        Get rolling average token usage per subtask.

        Returns:
            Rolling average, or DEFAULT_TOKENS_PER_SUBTASK if insufficient data
        """
        history = self._load_token_history()

        # Use rolling average if we have at least 5 samples
        if history["rolling_average"] is not None and len(history["subtasks"]) >= 5:
            return int(history["rolling_average"])

        # Otherwise use conservative default
        return self.DEFAULT_TOKENS_PER_SUBTASK

    def check_context_capacity(
        self,
        current_tokens: int,
        subtasks_remaining: int,
    ) -> CapacityCheck:
        """
        Check if sufficient context remains to complete next subtask.

        Projects future usage based on rolling average and remaining subtasks.
        Warns at 80% utilization threshold.

        Args:
            current_tokens: Current token count used
            subtasks_remaining: Number of subtasks left to complete

        Returns:
            CapacityCheck with can_complete_next boolean and warning message

        Example:
            result = monitor.check_context_capacity(150000, 10)
            if not result.can_complete_next:
                print(f"Warning: {result.warning}")
                # Pause gracefully
        """
        # Get average tokens per subtask
        avg_tokens_per_subtask = self.get_rolling_average()

        # Project total tokens needed
        projected_tokens = current_tokens + (subtasks_remaining * avg_tokens_per_subtask)

        # Calculate utilization percentage
        utilization = projected_tokens / self.context_limit

        # Handle edge case: zero remaining subtasks means we're done
        if subtasks_remaining == 0:
            can_complete_next = True
        else:
            # Check if we can complete at least one more subtask without exceeding 80% threshold
            next_subtask_projected = current_tokens + avg_tokens_per_subtask
            can_complete_next = next_subtask_projected < (self.context_limit * self.WARNING_THRESHOLD)

        # Generate warning if above threshold
        warning = None
        if utilization >= self.WARNING_THRESHOLD:
            if not can_complete_next:
                warning = (
                    f"Context capacity warning: Context limit reached at 80%+ threshold. "
                    f"Projected usage: {projected_tokens:,} tokens "
                    f"({utilization * 100:.1f}% of {self.context_limit:,}). "
                    f"Pausing after current subtask. "
                    f"Resume will continue from next subtask."
                )
            else:
                warning = (
                    f"Context capacity warning: {utilization * 100:.1f}% utilization. "
                    f"Current: {current_tokens:,} tokens, "
                    f"Projected: {projected_tokens:,} tokens "
                    f"({subtasks_remaining} subtasks × {avg_tokens_per_subtask:,} avg). "
                    f"Consider pausing soon."
                )

        return CapacityCheck(
            can_complete_next=can_complete_next,
            current_tokens=current_tokens,
            projected_tokens=projected_tokens,
            utilization_percent=utilization * 100,
            warning=warning,
        )

    def get_token_history_summary(self) -> dict:
        """
        Get summary of token usage history.

        Returns:
            Dictionary with total_subtasks, rolling_average, and recent entries
        """
        history = self._load_token_history()
        recent_entries = history["subtasks"][-10:]  # Last 10 entries

        return {
            "total_subtasks": len(history["subtasks"]),
            "rolling_average": history["rolling_average"],
            "recent_entries": recent_entries,
            "metadata": history["metadata"],
        }

    def reset_history(self) -> None:
        """
        Reset token history (useful for testing or new builds).

        This will delete all token usage data and reinitialize the file.
        """
        self._init_token_history()
