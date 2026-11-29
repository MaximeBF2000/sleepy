# Sleepy

A small native macOS app, written in Python. Set a number of minutes, watch the
countdown, add **5** or **15** minutes, or cancel. No administrator password needed.

When the timer finishes, Sleepy hides its window, clicks once in the center of the
**main display**, calls macOS's login framework to lock the Mac, confirms the lock,
and runs `pmset sleepnow`.

## Run

Requires macOS 13+ and Python 3.11+ for development. A packaged app includes Python.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python run_sleepy.py
```

Or run `./scripts/run.sh` for first-time setup and launch.

For a safe preview that does **not** click, lock, or sleep:

```sh
./scripts/run.sh --dry-run
```

## Build a double-clickable app

```sh
./scripts/build.sh
open dist/Sleepy.app
```

Copy `dist/Sleepy.app` to Applications **before granting Accessibility access**.
The app is built for the machine's CPU architecture. It is locally ad-hoc signed;
distribution to other people would require your Apple Developer signing identity
and notarization. Rebuilding or moving it may require re-granting Accessibility.

## First use

1. Open Sleepy and choose **Start timer**.
2. Follow the prompt to **System Settings → Privacy & Security → Accessibility**.
3. Enable Sleepy. If missing, use **+** and select your built app. Return to Sleepy
   and start the timer again. If macOS asks you to relaunch, quit and reopen it.

When running from source, macOS may attribute permission to Python or the terminal;
the built app gives a clearer, stable permission entry. No Screen Recording or
Automation permission is needed.

## Behavior

- Whole minutes, from 1 to 1440. Return starts the timer; Escape cancels it.
- Close the window to keep the timer running in the menu bar. Use the menu-bar
  icon to reopen it, add time, cancel, or quit. **Quitting cancels the timer**.
- Sleepy prevents *idle system sleep* while a timer is active. Your display can
  still turn off. Closing the lid or choosing Sleep manually can suspend the app.
- The deadline uses wall-clock time: time spent asleep counts. An overdue timer
  runs once when the Mac wakes. Changing the system clock changes time remaining.
- Place the video on the main display with its play/pause area at the center.
  A click only pauses a player that supports click-to-pause; it could resume an
  already paused video or activate whatever is at that position.
- If the screen is already locked at expiry, Sleepy skips the click and lock
  request and requests sleep directly.
- Lock verification uses macOS's `CGSSessionScreenIsLocked` session dictionary key.
  Apple does not document this key; if macOS stops exposing it, Sleepy reports an
  error and does not request sleep.
- Locking uses the private `SACLockScreenImmediate` function from Apple's login
  framework, as used by [Hammerspoon](https://github.com/Hammerspoon/hammerspoon/blob/master/extensions/caffeinate/libcaffeinate.m).
  This works independently of keyboard layout and shortcut settings. Apple could
  change this function in a future macOS release; if it is unavailable, Sleepy
  reports the failure instead of falling back to a layout-dependent shortcut.
- Errors appear in the app and are logged to `~/Library/Logs/Sleepy/sleepy.log`.
  macOS controls the final sleep transition; hardware and other apps can affect it.

## Code layout

| File | Responsibility |
| --- | --- |
| `sleepy/app.py` | Native window, menu bar, UI events, background action dispatch |
| `sleepy/timer.py` | Deadline, duration validation, formatting; no macOS dependencies |
| `sleepy/macos.py` | Accessibility, click, lock, sleep, idle-sleep assertion |
| `run_sleepy.py` | Application entry point |
| `scripts/build.sh` | Standalone `.app` packaging with PyInstaller |

No web server, browser runtime, or UI framework beyond Apple's AppKit. PyObjC
provides the Python bindings. The sleep action runs off the main thread so the
window stays responsive; UI updates are dispatched back to the main thread.

## Tests

```sh
.venv/bin/python -m unittest discover -s tests -v
```

Tests cover countdown behavior, invalid durations, one-shot expiration, click
coordinates, action order, missing permissions, lock failures, command failures,
and process cleanup. All system side effects are mocked.

To exercise the real AppKit controls with harmless dry-run expiration:

```sh
.venv/bin/python scripts/smoke_ui.py
```

This opens a temporary window, checks the controls, and exits automatically.

For a real end-to-end check, save your work, play a video at the main display's
center, grant Accessibility, and set a one-minute timer. Confirm one click, a
locked screen, and sleep. After waking, verify that cancellation and adding time
work. This is intentionally a manual check because it locks and sleeps your Mac.
