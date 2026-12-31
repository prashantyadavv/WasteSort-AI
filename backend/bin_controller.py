"""
Smart Waste Segregation System — Bin Controller
-----------------------------------------------
Hardware-control abstraction for sorting actuators (servo motor, conveyor
belt, or robotic arm). Runs in simulation mode by default so no physical
hardware is required, with a per-bin cooldown to avoid repeated triggers.
"""

from datetime import datetime
from threading import Lock
import time
from typing import Any

import config


def _bin_to_command(bin_name: str) -> str:
    """Convert a human-readable bin name into a standardized servo command."""
    slug = (
        bin_name.strip()
        .upper()
        .replace("/", "_")
        .replace("-", "_")
        .replace(" ", "_")
    )
    return f"MOVE_TO_{slug}"


class BinController:
    """Controls servo/conveyor bin routing with cooldown protection."""

    def __init__(
        self,
        cooldown_seconds: float | None = None,
        simulation_mode: bool | None = None,
        max_log_entries: int = 200,
    ):
        self.cooldown_seconds = (
            config.SERVO_COOLDOWN_SECONDS
            if cooldown_seconds is None
            else float(cooldown_seconds)
        )
        self.simulation_mode = (
            config.SIMULATION_MODE if simulation_mode is None else bool(simulation_mode)
        )
        self._max_log_entries = max_log_entries
        self._lock = Lock()
        self._last_trigger_times: dict[str, float] = {}
        self._action_log: list[dict[str, Any]] = []

    def control_servo(self, bin_name: str) -> dict[str, Any] | None:
        """
        Issue a servo command to route waste to ``bin_name`` if its cooldown
        window has elapsed. Returns an action dictionary when triggered, or
        ``None`` when suppressed by cooldown.
        """
        if not bin_name:
            return None

        now_mono = time.monotonic()
        with self._lock:
            last_time = self._last_trigger_times.get(bin_name)
            if last_time is not None and (now_mono - last_time) < self.cooldown_seconds:
                return None

            self._last_trigger_times[bin_name] = now_mono
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            command = _bin_to_command(bin_name)

            action = {
                "bin_name": bin_name,
                "action": command,
                "timestamp": timestamp,
                "simulated": self.simulation_mode,
            }
            self._action_log.insert(0, action)
            if len(self._action_log) > self._max_log_entries:
                self._action_log = self._action_log[: self._max_log_entries]

        mode_tag = "SERVO SIM" if self.simulation_mode else "SERVO HW"
        print(f"[{mode_tag}] {command} — {timestamp}")
        return action

    def get_cooldown_remaining(self, bin_name: str) -> float:
        """Return seconds remaining before ``bin_name`` can trigger again."""
        with self._lock:
            last_time = self._last_trigger_times.get(bin_name)
            if last_time is None:
                return 0.0
            remaining = self.cooldown_seconds - (time.monotonic() - last_time)
            return round(max(0.0, remaining), 2)

    def get_last_action(self) -> dict[str, Any] | None:
        """Return the most recent servo action, or None if none occurred."""
        with self._lock:
            return dict(self._action_log[0]) if self._action_log else None

    def get_action_log(self, limit: int | None = None) -> list[dict[str, Any]]:
        """Return servo action history (newest first)."""
        with self._lock:
            items = self._action_log if limit is None else self._action_log[:limit]
            return [dict(item) for item in items]

    def reset(self) -> None:
        """Clear cooldown timers and action history."""
        with self._lock:
            self._last_trigger_times.clear()
            self._action_log.clear()
