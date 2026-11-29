"""Native AppKit UI. Timer state and macOS actions are kept in separate modules."""

import argparse
from datetime import datetime
import logging
from pathlib import Path
import sys
import threading

import AppKit as App
from Foundation import NSObject, NSTimer
import objc
from PyObjCTools import AppHelper

from sleepy.macos import (
    IdleSleepInhibitor, SleepAction, has_accessibility_permission,
    open_accessibility_settings,
)
from sleepy.timer import Countdown, format_remaining, parse_minutes

LOGGER = logging.getLogger(__name__)


class SleepyDelegate(NSObject):
    def applicationDidFinishLaunching_(self, notification):
        self.countdown = Countdown()
        self.inhibitor = IdleSleepInhibitor()
        self.action = SleepAction(dry_run="--dry-run" in sys.argv)
        self.busy = False
        self.buildMenu()
        self.buildWindow()
        self.buildStatusItem()
        self.refresh()
        self.ticker = NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
            0.25, self, "tick:", None, True,
        )
        self.showWindow_(None)

    @objc.python_method
    def label(self, text, frame, size=14, secondary=False):
        label = App.NSTextField.labelWithString_(text)
        label.setFrame_(frame)
        label.setFont_(App.NSFont.systemFontOfSize_(size))
        label.setAlignment_(App.NSTextAlignmentCenter)
        if secondary:
            label.setTextColor_(App.NSColor.secondaryLabelColor())
        self.window.contentView().addSubview_(label)
        return label

    @objc.python_method
    def button(self, title, frame, selector):
        button = App.NSButton.alloc().initWithFrame_(frame)
        button.setTitle_(title)
        button.setBezelStyle_(App.NSBezelStyleRounded)
        button.setTarget_(self)
        button.setAction_(selector)
        self.window.contentView().addSubview_(button)
        return button

    def buildMenu(self):
        menu = App.NSMenu.alloc().init()
        root = App.NSMenuItem.alloc().init()
        menu.addItem_(root)
        app_menu = App.NSMenu.alloc().initWithTitle_("Sleepy")
        root.setSubmenu_(app_menu)
        app_menu.addItemWithTitle_action_keyEquivalent_("About Sleepy", "about:", "")
        app_menu.addItem_(App.NSMenuItem.separatorItem())
        app_menu.addItemWithTitle_action_keyEquivalent_("Hide Sleepy", "hide:", "h")
        app_menu.addItem_(App.NSMenuItem.separatorItem())
        app_menu.addItemWithTitle_action_keyEquivalent_("Quit Sleepy", "terminate:", "q")
        # Standard editing shortcuts for the minutes field.
        edit_root = App.NSMenuItem.alloc().init()
        menu.addItem_(edit_root)
        edit = App.NSMenu.alloc().initWithTitle_("Edit")
        edit_root.setSubmenu_(edit)
        for title, action, key in (
            ("Cut", "cut:", "x"), ("Copy", "copy:", "c"),
            ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a"),
        ):
            edit.addItemWithTitle_action_keyEquivalent_(title, action, key)
        App.NSApp.setMainMenu_(menu)

    def buildWindow(self):
        self.window = App.NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
            ((0, 0), (420, 430)),
            App.NSWindowStyleMaskTitled | App.NSWindowStyleMaskClosable
            | App.NSWindowStyleMaskMiniaturizable,
            App.NSBackingStoreBuffered, False,
        )
        self.window.setTitle_("Sleepy" + (" · Preview" if self.action.dry_run else ""))
        self.window.setReleasedWhenClosed_(False)
        self.window.center()
        self.label("Sleep, on your schedule.", ((24, 365), (372, 28)), 21)
        self.caption = self.label("Set a timer and settle in.", ((24, 335), (372, 22)), 13, True)
        self.clock_label = self.label("00:00", ((24, 244), (372, 72)), 56)
        self.clock_label.setFont_(App.NSFont.monospacedDigitSystemFontOfSize_weight_(
            56, App.NSFontWeightLight,
        ))
        self.finish_label = self.label("Ready when you are", ((24, 215), (372, 23)), 13, True)

        self.minutes_label = self.label("Sleep in", ((68, 155), (70, 28)))
        self.minutes_field = App.NSTextField.alloc().initWithFrame_(((145, 156), (70, 28)))
        self.minutes_field.setStringValue_("30")
        self.minutes_field.setAlignment_(App.NSTextAlignmentCenter)
        self.minutes_field.setFont_(App.NSFont.systemFontOfSize_(17))
        self.minutes_field.setTarget_(self)
        self.minutes_field.setAction_("start:")
        self.window.contentView().addSubview_(self.minutes_field)
        self.unit_label = self.label("minutes", ((224, 155), (80, 28)))

        self.start_button = self.button("Start timer", ((115, 99), (190, 38)), "start:")
        self.start_button.setKeyEquivalent_("\r")
        self.add_five = self.button("+5 min", ((68, 155), (135, 32)), "addFive:")
        self.add_fifteen = self.button("+15 min", ((217, 155), (135, 32)), "addFifteen:")
        self.cancel_button = self.button("Cancel timer", ((115, 99), (190, 38)), "cancel:")
        self.cancel_button.setKeyEquivalent_("\x1b")
        footer = "Preview: no click, lock, or sleep" if self.action.dry_run else "One center click → lock → sleep"
        self.label(footer, ((24, 58), (372, 20)), 12, True)
        self.settings_button = self.button("Accessibility settings…", ((110, 18), (200, 28)), "settings:")
        self.window.setInitialFirstResponder_(self.minutes_field)

    def buildStatusItem(self):
        self.status_item = App.NSStatusBar.systemStatusBar().statusItemWithLength_(
            App.NSVariableStatusItemLength,
        )
        menu = App.NSMenu.alloc().init()
        for title, action in (
            ("Show Sleepy", "showWindow:"), ("Add 5 minutes", "addFive:"),
            ("Add 15 minutes", "addFifteen:"), ("Cancel timer", "cancel:"),
        ):
            item = menu.addItemWithTitle_action_keyEquivalent_(title, action, "")
            item.setTarget_(self)
        menu.addItem_(App.NSMenuItem.separatorItem())
        menu.addItemWithTitle_action_keyEquivalent_("Quit Sleepy", "terminate:", "")
        self.status_item.setMenu_(menu)

    def validateMenuItem_(self, item):
        if item.action() in ("addFive:", "addFifteen:", "cancel:"):
            return self.countdown.active and not self.busy
        return True

    def showWindow_(self, sender):
        App.NSApp.activateIgnoringOtherApps_(True)
        self.window.makeKeyAndOrderFront_(None)

    def applicationShouldHandleReopen_hasVisibleWindows_(self, application, visible):
        self.showWindow_(None)
        return True

    def applicationShouldTerminateAfterLastWindowClosed_(self, application):
        return False  # The menu-bar countdown keeps running after closing the window.

    def applicationWillTerminate_(self, notification):
        self.inhibitor.stop()

    def about_(self, sender):
        self.alert("Sleepy", "A little timer for a good night's sleep.\n\n"
                   "Close the window to keep the timer in the menu bar. "
                   "Quit Sleepy to cancel it.")

    def settings_(self, sender):
        open_accessibility_settings()

    @objc.python_method
    def alert(self, title, message):
        alert = App.NSAlert.alloc().init()
        alert.setMessageText_(title)
        alert.setInformativeText_(message)
        alert.addButtonWithTitle_("OK")
        alert.runModal()

    def start_(self, sender):
        if self.busy or self.countdown.active:
            return
        try:
            minutes = parse_minutes(self.minutes_field.stringValue())
        except ValueError as error:
            self.alert("Choose a duration", str(error))
            return
        if not self.action.dry_run and not has_accessibility_permission():
            alert = App.NSAlert.alloc().init()
            alert.setMessageText_("Allow the center-screen click")
            alert.setInformativeText_(
                "Enable Sleepy in System Settings → Privacy & Security → Accessibility. "
                "If it is not listed, use + to add this app. Then return and start your timer.\n\n"
                "When running from Python, macOS may list your terminal or Python instead."
            )
            alert.addButtonWithTitle_("Open Settings")
            alert.addButtonWithTitle_("Later")
            if alert.runModal() == App.NSAlertFirstButtonReturn:
                open_accessibility_settings()
            return
        try:
            self.inhibitor.start()
        except OSError as error:
            self.alert("Could not start the timer", str(error))
            return
        self.countdown.start(minutes)
        self.refresh()
        self.window.makeFirstResponder_(None)

    def addFive_(self, sender):
        self.addMinutes(5)

    def addFifteen_(self, sender):
        self.addMinutes(15)

    @objc.python_method
    def addMinutes(self, minutes):
        if self.countdown.active and not self.busy:
            self.countdown.add(minutes)
            self.refresh()

    def cancel_(self, sender):
        if not self.busy:
            self.countdown.cancel()
            self.inhibitor.stop()
            self.refresh()

    def tick_(self, timer):
        if self.countdown.take_expired():
            self.busy = True
            self.inhibitor.stop()
            self.refresh()
            # Hide every Sleepy window before clicking, including when frontmost.
            App.NSApp.hide_(None)
            # Give the window server time to reveal the video beneath our window.
            AppHelper.callLater(0.5, self.beginAction)
        elif not self.busy:
            self.refresh()

    @objc.python_method
    def beginAction(self):
        threading.Thread(target=self.runAction, name="sleep-action", daemon=True).start()

    @objc.python_method
    def runAction(self):
        try:
            self.action.run()
        except Exception as error:
            LOGGER.exception("Sleep sequence failed")
            AppHelper.callAfter(self.finishAction, str(error))
        else:
            AppHelper.callAfter(self.finishAction, None)

    @objc.python_method
    def finishAction(self, error):
        self.busy = False
        self.refresh()
        if error:
            self.showWindow_(None)
            self.alert("Sleep sequence stopped", error)
        elif self.action.dry_run:
            self.showWindow_(None)
            self.alert("Preview complete", "The timer finished. In normal mode, Sleepy would "
                       "click the main display's center, lock the Mac, and request sleep.")

    def refresh(self):
        active = self.countdown.active
        for control in (self.minutes_label, self.minutes_field, self.unit_label, self.start_button):
            control.setHidden_(active or self.busy)
        for control in (self.add_five, self.add_fifteen, self.cancel_button):
            control.setHidden_(not active or self.busy)
        remaining = format_remaining(self.countdown.remaining)
        self.clock_label.setStringValue_(remaining if active else "00:00")
        self.caption.setStringValue_("Time to wind down." if active else "Set a timer and settle in.")
        if active:
            finish = datetime.fromtimestamp(self.countdown.deadline).strftime("%H:%M")
            self.finish_label.setStringValue_(f"Sleep at {finish}")
        else:
            self.finish_label.setStringValue_("Getting ready to sleep…" if self.busy else "Ready when you are")
        self.status_item.button().setTitle_(f"◔ {remaining}" if active else "◔")
        self.status_item.button().setToolTip_(f"Sleepy · {remaining} remaining" if active else "Sleepy")
        self.settings_button.setHidden_(self.action.dry_run or has_accessibility_permission())


def main():
    parser = argparse.ArgumentParser(description="Sleepy — a native macOS sleep timer")
    parser.add_argument("--dry-run", action="store_true", help="Preview without clicking, locking, or sleeping")
    parser.parse_args()
    log_directory = Path.home() / "Library" / "Logs" / "Sleepy"
    from logging.handlers import RotatingFileHandler

    try:
        log_directory.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(log_directory / "sleepy.log", maxBytes=500_000, backupCount=1)
    except OSError:
        # A read-only home directory should not stop the sleep timer from opening.
        handler = logging.StreamHandler()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[handler],
    )
    application = App.NSApplication.sharedApplication()
    application.setActivationPolicy_(App.NSApplicationActivationPolicyRegular)
    delegate = SleepyDelegate.alloc().init()
    application.setDelegate_(delegate)
    AppHelper.runEventLoop()
