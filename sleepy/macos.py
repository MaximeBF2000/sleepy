"""All system side effects live here; the countdown knows nothing about them."""

import ctypes
import logging
import subprocess
import time

import Quartz

LOGGER = logging.getLogger(__name__)


def has_accessibility_permission() -> bool:
    return bool(Quartz.CGPreflightPostEventAccess())


def open_accessibility_settings() -> None:
    subprocess.Popen([
        "/usr/bin/open",
        "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
    ])


class IdleSleepInhibitor:
    """Keep an unattended countdown alive without preventing display sleep."""

    def __init__(self) -> None:
        self.process: subprocess.Popen | None = None

    def start(self) -> None:
        if self.process is None:
            # -w also releases the assertion if Sleepy crashes or is force-quit.
            import os

            self.process = subprocess.Popen([
                "/usr/bin/caffeinate", "-i", "-w", str(os.getpid()),
            ])

    def stop(self) -> None:
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.process = None


class SleepAction:
    """Click once, lock, then request sleep. Call on a background thread."""

    def __init__(self, dry_run: bool = False) -> None:
        self.dry_run = dry_run

    def run(self) -> None:
        if self.dry_run:
            LOGGER.info("Dry run: would click the main display center, lock, then sleep.")
            return
        if not has_accessibility_permission():
            raise RuntimeError(
                "Accessibility access is missing. Enable Sleepy in System Settings "
                "→ Privacy & Security → Accessibility, then start a new timer."
            )
        if self._is_locked():
            # Never click/type into an existing lock screen. Sleep is still useful.
            self._sleep()
            return
        self._click_center()
        time.sleep(0.3)  # Let the player handle the click before leaving the session.
        self._lock()
        # Wait for the lock to take effect before sleeping. This session dictionary
        # key is supplied by macOS but undocumented; fail visibly if unavailable.
        for _ in range(50):
            if self._is_locked():
                self._sleep()
                return
            time.sleep(0.1)
        raise RuntimeError(
            "macOS did not confirm that the screen locked. Sleep was not requested. "
            "Your Mac may have a policy that prevents screen locking."
        )

    @staticmethod
    def _is_locked() -> bool:
        session = Quartz.CGSessionCopyCurrentDictionary() or {}
        return bool(session.get("CGSSessionScreenIsLocked", False))

    @staticmethod
    def _click_center() -> None:
        bounds = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID())
        center = (
            bounds.origin.x + bounds.size.width / 2,
            bounds.origin.y + bounds.size.height / 2,
        )
        for kind in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
            event = Quartz.CGEventCreateMouseEvent(
                None, kind, center, Quartz.kCGMouseButtonLeft,
            )
            if event is None:
                raise RuntimeError("macOS could not create the center-screen click.")
            Quartz.CGEventSetIntegerValueField(event, Quartz.kCGMouseEventClickState, 1)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    @staticmethod
    def _lock() -> None:
        # Use the same private login-framework entry point as Hammerspoon.
        # A hard-coded keyboard shortcut depends on the user's keyboard layout
        # (key code 12 is Q on US keyboards, but A on French keyboards).
        # See https://github.com/Hammerspoon/hammerspoon/blob/master/extensions/caffeinate/libcaffeinate.m
        try:
            framework = ctypes.CDLL(
                "/System/Library/PrivateFrameworks/login.framework/Versions/Current/login"
            )
            lock_screen = framework.SACLockScreenImmediate
        except (OSError, AttributeError) as error:
            raise RuntimeError(
                "This macOS version does not provide the screen-lock function. "
                "Sleep was not requested."
            ) from error
        lock_screen.argtypes = []
        lock_screen.restype = None
        lock_screen()
        # This call has no documented return value. run() verifies actual lock
        # state independently before requesting sleep.
        LOGGER.info("Requested screen lock using the macOS login framework")

    @staticmethod
    def _sleep() -> None:
        result = subprocess.run(
            ["/usr/bin/pmset", "sleepnow"],
            capture_output=True, text=True, timeout=15, check=False,
        )
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or result.stdout.strip()
                               or "macOS rejected the sleep request.")
