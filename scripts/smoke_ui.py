"""Exercise the native UI in dry-run mode; never clicks, locks, or sleeps.

Run from the project root: .venv/bin/python scripts/smoke_ui.py
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.argv.append("--dry-run")

import AppKit as App
import objc
from PyObjCTools import AppHelper

from sleepy.app import SleepyDelegate


class SmokeDelegate(SleepyDelegate):
    @objc.python_method
    def alert(self, title, message):
        assert title == "Preview complete", (title, message)
        assert not self.countdown.active
        assert not self.busy
        print("UI smoke passed: start, countdown, add time, cancel, expiration, dry-run action.", flush=True)
        AppHelper.stopEventLoop()


def check_controls():
    try:
        delegate.minutes_field.setStringValue_("1")
        delegate.start_(None)
        assert delegate.countdown.remaining == 60
        assert delegate.start_button.isHidden()
        assert not delegate.cancel_button.isHidden()
        delegate.addFive_(None)
        assert delegate.countdown.remaining == 360
        delegate.addFifteen_(None)
        assert delegate.countdown.remaining == 1260
        # Render the active window for layout inspection without screen capture.
        view = delegate.window.contentView()
        bitmap = view.bitmapImageRepForCachingDisplayInRect_(view.bounds())
        view.cacheDisplayInRect_toBitmapImageRep_(view.bounds(), bitmap)
        output = Path(__file__).resolve().parents[1] / "build" / "ui-preview.png"
        output.parent.mkdir(parents=True, exist_ok=True)
        bitmap.representationUsingType_properties_(App.NSBitmapImageFileTypePNG, {}).writeToFile_atomically_(str(output), True)
        delegate.cancel_(None)
        assert not delegate.countdown.active
        assert delegate.inhibitor.process is None
        assert not delegate.start_button.isHidden()
        delegate.start_(None)
        delegate.countdown.deadline = delegate.countdown.clock() - 1
        delegate.tick_(None)
        assert delegate.busy
        assert delegate.inhibitor.process is None
    except BaseException:
        import traceback

        traceback.print_exc()
        delegate.inhibitor.stop()
        raise SystemExit(1)


application = App.NSApplication.sharedApplication()
application.setActivationPolicy_(App.NSApplicationActivationPolicyRegular)
delegate = SmokeDelegate.alloc().init()
application.setDelegate_(delegate)
AppHelper.callLater(0.5, check_controls)
AppHelper.runEventLoop()
