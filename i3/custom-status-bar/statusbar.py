#!/usr/bin/env python3
"""Modular, zero-dependency i3bar status wrapper.

Runs `i3status` (JSON / i3bar format) as a child process and prepends blocks
produced by modules in ./modules. Handles i3bar click events on stdin and
dispatches them to the module owning the clicked block.

Usage in i3 config:
    bar { status_command ~/dotfiles/i3/custom-status-bar/statusbar.py }

Adding a module: drop a file in modules/ defining a subclass of
modules.base.Module, then add its name to MODULES below (order = left→right).
"""
import importlib
import json
import os
import select
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

from modules.base import Module, log  # noqa: E402

# Ordered list of modules (file names in modules/) prepended before i3status.
MODULES = ["prs", "dekit"]

I3STATUS_CMD = ["i3status"]
TICK = 1.0  # seconds; max time between redraws of our own modules


def load_modules():
    mods = []
    for name in MODULES:
        try:
            mod = importlib.import_module(f"modules.{name}")
            for obj in vars(mod).values():
                if isinstance(obj, type) and issubclass(obj, Module) and obj is not Module:
                    inst = obj()
                    inst.start()
                    mods.append(inst)
                    break
        except Exception as e:  # never let a bad module kill the bar
            log(f"failed to load module {name}: {e!r}")
    return mods


class I3Status:
    """Child i3status process; yields its latest block list. Restarts on death."""

    def __init__(self):
        self.proc = None
        self.blocks = []
        self.buf = b""
        self.last_start = 0.0
        self.spawn()

    def spawn(self):
        if time.time() - self.last_start < 5:
            return
        self.last_start = time.time()
        try:
            self.proc = subprocess.Popen(I3STATUS_CMD, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            os.set_blocking(self.proc.stdout.fileno(), False)
        except Exception as e:
            log(f"cannot start i3status: {e!r}")
            self.proc = None

    def fd(self):
        if self.proc is None or self.proc.poll() is not None:
            self.proc = None
            self.spawn()
        return self.proc.stdout if self.proc else None

    def read(self):
        """Read available output; return True if blocks changed."""
        try:
            chunk = self.proc.stdout.read()
        except Exception:
            chunk = None
        if not chunk:
            if chunk == b"":  # EOF
                self.proc = None
            return False
        self.buf += chunk
        changed = False
        while b"\n" in self.buf:
            line, self.buf = self.buf.split(b"\n", 1)
            line = line.strip().lstrip(b",")
            if not line.startswith(b"[") or line == b"[":
                continue  # header / opening bracket
            try:
                self.blocks = json.loads(line)
                changed = True
            except ValueError:
                pass
        return changed


def handle_click(raw, mods):
    raw = raw.strip().lstrip(",")
    if not raw or raw == "[":
        return
    try:
        ev = json.loads(raw)
    except ValueError:
        return
    name = ev.get("name", "")
    for m in mods:
        if name == m.name or name.startswith(m.name + ":"):
            try:
                m.on_click(ev)
            except Exception as e:
                log(f"{m.name} click error: {e!r}")


def collect(mods, status):
    out = []
    for m in mods:
        try:
            out.extend(m.blocks())
        except Exception as e:
            log(f"{m.name} render error: {e!r}")
    out.extend(status.blocks)
    return out


def main():
    mods = load_modules()
    status = I3Status()
    w = sys.stdout
    w.write(json.dumps({"version": 1, "click_events": True}) + "\n[\n[]\n")
    w.flush()
    stdin = sys.stdin
    os.set_blocking(stdin.fileno(), False)
    stdin_buf = ""
    last = None
    while True:
        fds = [stdin]
        sfd = status.fd()
        if sfd:
            fds.append(sfd)
        try:
            ready, _, _ = select.select(fds, [], [], TICK)
        except (OSError, ValueError):
            ready = []
        if sfd in ready:
            status.read()
        if stdin in ready:
            try:
                data = stdin.read()
            except Exception:
                data = None
            if data == "":
                # i3bar closed our stdin; keep going without clicks
                os.set_blocking(stdin.fileno(), True)
                stdin = open(os.devnull)
            elif data:
                stdin_buf += data
                while "\n" in stdin_buf:
                    line, stdin_buf = stdin_buf.split("\n", 1)
                    handle_click(line, mods)
        line = json.dumps(collect(mods, status), separators=(",", ":"))
        if line != last:
            last = line
            try:
                w.write("," + line + "\n")
                w.flush()
            except BrokenPipeError:
                return


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
