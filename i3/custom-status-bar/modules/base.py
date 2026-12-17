"""Base class for status bar modules.

A module:
  * sets `name` (used as block "name"; sub-blocks may use "name:instance")
  * sets `interval` (seconds between `poll()` calls, run in a background thread
    so slow commands never block the bar)
  * implements `poll()` -> list of i3bar block dicts (cached and rendered)
  * optionally implements `on_click(event)`; event is the i3bar click JSON
    (keys: name, instance, button, x, y, ...). Call `self.refresh()` to force
    an immediate re-poll.
"""
import os
import sys
import threading
import time

LOG = os.path.expanduser("~/.cache/i3-custom-status-bar.log")


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(time.strftime("%F %T ") + msg + "\n")
    except Exception:
        print(msg, file=sys.stderr)


class Module:
    name = "module"
    interval = 5.0

    def __init__(self):
        self._blocks = []
        self._wake = threading.Event()

    def start(self):
        threading.Thread(target=self._loop, daemon=True, name=self.name).start()

    def _loop(self):
        while True:
            # Clear before polling: a refresh() landing during poll() then
            # makes the wait below return at once (one fresh repoll), while a
            # stale wakeup can never spin the loop with no delay at all.
            self._wake.clear()
            try:
                self._blocks = self.poll() or []
            except Exception as e:
                log(f"{self.name} poll error: {e!r}")
                self._blocks = [{"name": self.name, "full_text": f"{self.name}: err", "color": "#ff5555"}]
            self._wake.wait(self.interval)

    def refresh(self):
        self._wake.set()

    def blocks(self):
        return self._blocks

    def poll(self):
        return []

    def on_click(self, event):
        pass
