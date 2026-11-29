"""Test ordering and failure handling without posting events or sleeping the Mac."""

import subprocess
import unittest
from unittest.mock import patch

from sleepy.macos import IdleSleepInhibitor, SleepAction


class SleepActionTests(unittest.TestCase):
    def test_click_then_lock_then_sleep(self):
        events = []
        action = SleepAction()
        with (
            patch("sleepy.macos.has_accessibility_permission", return_value=True),
            patch.object(action, "_is_locked", side_effect=[False, False, True]),
            patch.object(action, "_click_center", side_effect=lambda: events.append("click")),
            patch.object(action, "_lock", side_effect=lambda: events.append("lock")),
            patch.object(action, "_sleep", side_effect=lambda: events.append("sleep")),
            patch("sleepy.macos.time.sleep"),
        ):
            action.run()
        self.assertEqual(events, ["click", "lock", "sleep"])

    def test_unconfirmed_lock_never_sleeps(self):
        action = SleepAction()
        with (
            patch("sleepy.macos.has_accessibility_permission", return_value=True),
            patch.object(action, "_is_locked", return_value=False),
            patch.object(action, "_click_center"), patch.object(action, "_lock"),
            patch.object(action, "_sleep") as sleep,
            patch("sleepy.macos.time.sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "did not confirm"):
                action.run()
            sleep.assert_not_called()

    def test_dry_run_has_no_system_side_effects(self):
        with (
            patch("sleepy.macos.Quartz.CGEventPost") as post,
            patch("sleepy.macos.subprocess.run") as run,
            patch("sleepy.macos.ctypes.CDLL") as load_framework,
        ):
            SleepAction(dry_run=True).run()
            post.assert_not_called()
            run.assert_not_called()
            load_framework.assert_not_called()

    def test_lock_calls_native_function_without_keyboard_events(self):
        with (
            patch("sleepy.macos.ctypes.CDLL") as load_framework,
            patch("sleepy.macos.Quartz.CGEventCreateKeyboardEvent") as keyboard,
        ):
            SleepAction._lock()
            lock = load_framework.return_value.SACLockScreenImmediate
            self.assertEqual(lock.argtypes, [])
            self.assertIsNone(lock.restype)
            lock.assert_called_once_with()
            keyboard.assert_not_called()

    def test_missing_lock_framework_or_function_reports_failure(self):
        for error in (OSError("missing framework"), AttributeError("missing symbol")):
            with self.subTest(error=error), patch("sleepy.macos.ctypes.CDLL", side_effect=error):
                with self.assertRaisesRegex(RuntimeError, "does not provide"):
                    SleepAction._lock()

    def test_lock_request_failure_never_sleeps(self):
        action = SleepAction()
        with (
            patch("sleepy.macos.has_accessibility_permission", return_value=True),
            patch.object(action, "_is_locked", return_value=False),
            patch.object(action, "_click_center"),
            patch.object(action, "_lock", side_effect=RuntimeError("Lock unavailable")),
            patch.object(action, "_sleep") as sleep,
            patch("sleepy.macos.time.sleep"),
        ):
            with self.assertRaisesRegex(RuntimeError, "Lock unavailable"):
                action.run()
            sleep.assert_not_called()

    def test_permission_revoked_before_expiration(self):
        with (
            patch("sleepy.macos.has_accessibility_permission", return_value=False),
            patch("sleepy.macos.Quartz.CGEventPost") as post,
        ):
            with self.assertRaisesRegex(RuntimeError, "Accessibility"):
                SleepAction().run()
            post.assert_not_called()

    def test_already_locked_does_not_click_or_type(self):
        action = SleepAction()
        with (
            patch("sleepy.macos.has_accessibility_permission", return_value=True),
            patch.object(action, "_is_locked", return_value=True),
            patch.object(action, "_click_center") as click,
            patch.object(action, "_lock") as lock,
            patch.object(action, "_sleep") as sleep,
        ):
            action.run()
            click.assert_not_called()
            lock.assert_not_called()
            sleep.assert_called_once()

    def test_single_click_at_main_display_center(self):
        from types import SimpleNamespace

        bounds = SimpleNamespace(origin=SimpleNamespace(x=100, y=50), size=SimpleNamespace(width=800, height=600))
        with (
            patch("sleepy.macos.Quartz.CGMainDisplayID", return_value=1),
            patch("sleepy.macos.Quartz.CGDisplayBounds", return_value=bounds),
            patch("sleepy.macos.Quartz.CGEventCreateMouseEvent", return_value=object()) as create,
            patch("sleepy.macos.Quartz.CGEventSetIntegerValueField"),
            patch("sleepy.macos.Quartz.CGEventPost") as post,
        ):
            SleepAction._click_center()
            self.assertEqual(create.call_count, 2)  # One mouse-down + one mouse-up.
            self.assertEqual(post.call_count, 2)
            for call in create.call_args_list:
                self.assertEqual(call.args[2], (500, 350))

    def test_pmset_failure_is_reported(self):
        with patch("sleepy.macos.subprocess.run", return_value=subprocess.CompletedProcess([], 1, "", "denied")):
            with self.assertRaisesRegex(RuntimeError, "denied"):
                SleepAction._sleep()


class IdleSleepInhibitorTests(unittest.TestCase):
    def test_repeated_start_stop_cleans_up_one_process(self):
        with patch("sleepy.macos.subprocess.Popen") as popen:
            inhibitor = IdleSleepInhibitor()
            inhibitor.start()
            inhibitor.start()
            inhibitor.stop()
            inhibitor.stop()
            popen.assert_called_once()
            popen.return_value.terminate.assert_called_once()
            popen.return_value.wait.assert_called_once()


if __name__ == "__main__":
    unittest.main()
