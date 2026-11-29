"""Countdown state, independent of the UI and macOS APIs."""

import math
import time
from dataclasses import dataclass, field
from typing import Callable


def parse_minutes(value: str) -> int:
    """Accept whole minutes only, with a practical upper bound of 24 hours."""
    try:
        minutes = int(value.strip())
    except ValueError:
        raise ValueError("Enter a whole number of minutes, from 1 to 1440.") from None
    if not 1 <= minutes <= 1440:
        raise ValueError("Choose between 1 and 1440 minutes (24 hours).")
    return minutes


def format_remaining(seconds: int) -> str:
    hours, remainder = divmod(max(0, seconds), 3600)
    minutes, seconds = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes:02}:{seconds:02}"


@dataclass
class Countdown:
    # An absolute deadline includes time spent asleep if the Mac sleeps manually.
    clock: Callable[[], float] = field(default=time.time, repr=False)
    deadline: float | None = None

    @property
    def active(self) -> bool:
        return self.deadline is not None

    @property
    def remaining(self) -> int:
        if self.deadline is None:
            return 0
        return max(0, math.ceil(self.deadline - self.clock()))

    def start(self, minutes: int) -> None:
        if not 1 <= minutes <= 1440:
            raise ValueError("Choose between 1 and 1440 minutes.")
        self.deadline = self.clock() + minutes * 60

    def add(self, minutes: int) -> None:
        if not self.active:
            raise ValueError("Start a timer before adding time.")
        if minutes <= 0:
            raise ValueError("Added time must be positive.")
        self.deadline += minutes * 60

    def cancel(self) -> None:
        self.deadline = None

    def take_expired(self) -> bool:
        """Consume expiration once so UI ticks cannot trigger duplicate actions."""
        if self.active and self.remaining == 0:
            self.cancel()
            return True
        return False

