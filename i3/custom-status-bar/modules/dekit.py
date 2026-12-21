"""dekit status module.

Bar:   SERVICE  andromeda (master): FE   repo@PROJ-97: BE FE
       Task names are colored by state and individually clickable.
Menu:  click SERVICE → popup listing every project with its git worktrees
       (grouped, current branch shown); running ones show their tasks.

Clicks (bar):
  SERVICE          left / right → project menu
  project label    left  → open console (`dekit attach`); right → project actions
  task (FE/BE…)    left / right → task actions
Clicks (menu):
  row              left / right / → key → project actions
  task name        left / right → task actions
"""
import glob
import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import urlparse

from .base import Module, log

GREEN, YELLOW, RED, GREY, BLUE = "#50fa7b", "#f1fa8c", "#ff5555", "#888888", "#8be9fd"
# Live build state scraped from a ready task's screen (`dekit screen`): the
# last matching line wins. Covers Angular/Nx dev servers and Spring devtools.
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[()][A-Za-z0-9]|\r")
BUILD_PATTERNS = [
    (re.compile(r"Changes detected|Rebuilding|Building\.\.\.|Compiling\.\.\.|webpack: Compiling", re.I), "busy"),
    (re.compile(r"Application bundle generation failed|Failed to compile|^\s*✘ \[ERROR\]|\bERROR in\b|Build failed", re.I), "error"),
    (re.compile(r"Application bundle generation complete|Compiled successfully|Page reload sent|Component update sent|No output file changes|Local:", re.I), "ok"),
]
LABEL = "SERVICE"  # always-visible leading block; click it for the project menu
POPUP = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "popup.py")
# Where to look for projects (any dir containing dekit.yaml). Their git
# worktrees (e.g. Herdr's ~/.herdr/worktrees/...) are found via git.
PROJECT_GLOBS = ["~/Projects/*/dekit.yaml", "~/Projects/*/*/dekit.yaml"]
# Browsers tried in order to open a task's URL (the URL is appended);
# the first one found in PATH wins (new tab in the running instance).
BROWSER_CANDIDATES = ["chromium", "firefox"]
# Local dev-server URL as printed by the task (Angular "Local: http://...",
# "Serving on http://...", Vite, etc.); see find_url() for the selection rules.
URL_RE = re.compile(r"https?://(?:localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1?\]):\d{2,5}(?:/[^\s'\"<>)\]]*)?", re.I)
TIMEOUT = 3
ACTION_TIMEOUT = 60
INDEX_TTL = 15  # seconds to cache project/worktree/branch discovery
# Short display names for task paths; unlisted tasks show their own name.
ALIASES = {"frontend": "FE", "backend": "BE"}
TICKET_RE = re.compile(r"[A-Z][A-Z0-9]+-\d+", re.IGNORECASE)


# ---------------------------------------------------------------- helpers

def find_dekit():
    """Locate dekit even when i3 gives us a bare PATH (no nvm/zsh env)."""
    found = shutil.which("dekit")
    if found:
        return found
    home = os.path.expanduser("~")
    candidates = [os.path.join(home, ".local/bin/dekit")]
    nvm = sorted(
        glob.glob(os.path.join(home, ".nvm/versions/node/*/bin/dekit")),
        key=os.path.getmtime, reverse=True,
    )
    for c in candidates + nvm:
        if os.access(c, os.X_OK):
            return c
    return None


_SHELL_ENV = None
_SHELL_ENV_LOCK = threading.Lock()


def login_shell_env():
    """Environment of an interactive login zsh (sdkman, nvm, ...), captured once.

    i3 starts the bar with the bare X session env; dekit runners and their tasks
    (e.g. gradle for BE) inherit whatever we pass, so give them the full shell env.
    Falls back to os.environ if zsh fails.
    """
    global _SHELL_ENV
    with _SHELL_ENV_LOCK:
        if _SHELL_ENV is None:
            env = dict(os.environ)
            try:
                out = subprocess.run(
                    ["zsh", "-ilc", "env -0"], capture_output=True, timeout=10,
                    stdin=subprocess.DEVNULL, cwd=os.path.expanduser("~"),
                )
                parsed = {}
                for item in out.stdout.split(b"\0"):
                    k, sep, v = item.partition(b"=")
                    if sep and k and b"\n" not in k:
                        parsed[k.decode(errors="replace")] = v.decode(errors="replace")
                if out.returncode == 0 and parsed.get("PATH"):
                    env.update(parsed)
                else:
                    log(f"zsh env capture failed (rc={out.returncode}); using bare env")
            except Exception as e:
                log(f"zsh env capture failed: {e}; using bare env")
            _SHELL_ENV = env
        return dict(_SHELL_ENV)


def dekit_env(dekit):
    # Start from the user's zsh env; prepend dekit's dir so its
    # `#!/usr/bin/env node` shebang resolves regardless.
    env = login_shell_env()
    env["PATH"] = os.path.dirname(dekit) + os.pathsep + env.get("PATH", "")
    return env


def run_json(dekit, args):
    out = subprocess.run(
        [dekit, "--json", *args], capture_output=True, text=True,
        timeout=TIMEOUT, stdin=subprocess.DEVNULL, env=dekit_env(dekit),
    )
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip() or f"exit {out.returncode}")
    return json.loads(out.stdout)


def task_label(t):
    label = t.get("label") or t.get("path", "?").rsplit("/", 1)[-1]
    return ALIASES.get(label, label)


def build_state(screen):
    """'busy' / 'error' / 'ok' / None from the newest matching screen line."""
    for line in reversed(ANSI_RE.sub("", screen).splitlines()):
        for pat, state in BUILD_PATTERNS:
            if pat.search(line):
                return state
    return None


def _normalise_url(url):
    """Localhost-ify a dev-server URL (127.0.0.1/[::1]/0.0.0.0 -> localhost).

    Passkeys (WebAuthn) do not work on 127.0.0.1, and the bar's copy/open
    links are how the owner reaches local apps — so always present the
    `localhost` form, never the IP literal the server happened to print.
    """
    url = url.rstrip(".,;:")
    return re.sub(r"//(?:127\.0\.0\.1|0\.0\.0\.0|\[::1?\])", "//localhost", url, count=1)


def find_url(screen):
    """The local app URL printed on a task's screen, normalised; or None.

    The last printed URL normally wins, but `/api/...` URLs are skipped
    when a non-API URL exists: several servers (wish, pellets) print their
    API/health endpoint after the app root (".../api/health",
    ".../api/pellets"), and the bar must offer the app root
    (`http://localhost:<port>`), never a link into the API.
    """
    found = [_normalise_url(u) for u in URL_RE.findall(ANSI_RE.sub("", screen))]
    if not found:
        return None
    non_api = [u for u in found if not urlparse(u).path.startswith("/api/")]
    return (non_api or found)[-1]


def descendants(pid):
    """pid plus all of its descendant pids (via /proc)."""
    children = {}
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/stat") as f:
                ppid = int(f.read().rsplit(")", 1)[1].split()[1])
            children.setdefault(ppid, []).append(int(d))
        except (OSError, ValueError, IndexError):
            continue
    out, stack = set(), [pid]
    while stack:
        p = stack.pop()
        if p not in out:
            out.add(p)
            stack.extend(children.get(p, []))
    return out


def listening_ports(pids):
    """Sorted TCP ports any of pids listens on (via `ss -ltnpH`)."""
    try:
        out = subprocess.run(["ss", "-ltnpH"], capture_output=True, text=True, timeout=TIMEOUT).stdout
    except Exception:
        return []
    ports = set()
    for line in out.splitlines():
        cols = line.split()
        if len(cols) < 6:
            continue
        owners = {int(p) for p in re.findall(r"pid=(\d+)", line)}
        if owners & pids:
            try:
                ports.add(int(cols[3].rsplit(":", 1)[1]))
            except ValueError:
                pass
    return sorted(ports)


def is_orphan(runner):
    """Runner whose root dir was deleted (e.g. a removed worktree)."""
    root, pid = runner.get("root"), runner.get("pid")
    if not root or not pid or os.path.exists(root):
        return False
    try:
        cwd = os.readlink(f"/proc/{pid}/cwd")
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            cmd = f.read().decode(errors="replace")
    except OSError:
        return False
    return cwd.endswith(" (deleted)") and "dekit" in cmd


def kill_tree(pid, dekit):
    """SIGTERM pid + descendants (children first); SIGKILL leftovers after 2s; clean records."""
    import signal
    pids = sorted(descendants(pid) - {pid}, reverse=True) + [pid]
    for p in pids:
        try:
            os.kill(p, signal.SIGTERM)
        except OSError:
            pass

    def finish():
        time.sleep(2)
        for p in pids:
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
        try:
            subprocess.run([dekit, "runner", "clean"], capture_output=True, timeout=ACTION_TIMEOUT,
                           stdin=subprocess.DEVNULL, env=dekit_env(dekit))
        except Exception as e:
            log(f"dekit runner clean failed: {e!r}")

    threading.Thread(target=finish, daemon=True).start()


def git_project_name(root):
    """Name of the main checkout that `root` (a worktree) belongs to, or None."""
    try:
        out = subprocess.run(
            ["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"],
            capture_output=True, text=True, timeout=TIMEOUT,
        )
    except Exception:
        return None
    common = out.stdout.strip()
    if out.returncode != 0 or not common:
        return None
    main = os.path.dirname(os.path.realpath(common)) if os.path.basename(common) == ".git" else os.path.realpath(common)
    return None if os.path.realpath(root) == main else os.path.basename(main)


def git_branch(root):
    try:
        out = subprocess.run(["git", "-C", root, "branch", "--show-current"],
                             capture_output=True, text=True, timeout=TIMEOUT)
        return out.stdout.strip() or None
    except Exception:
        return None


def task_color(t):
    state = t.get("state", "")
    # A service is `running` until its `ready` check passes, then `ready`.
    if state == "running" and t.get("kind") == "service":
        build = t.get("_build")
        # Not ready yet: surface a failed/rebuilding first build, else still starting.
        return RED if build == "error" else BLUE if build == "busy" else YELLOW
    if state in ("ready", "running"):
        build = t.get("_build")
        return BLUE if build == "busy" else RED if build == "error" else GREEN
    if state in ("starting", "stopping", "restarting"):
        return YELLOW
    if state == "backoff" or t.get("reason") or (state == "exited" and (t.get("exit_code") or t.get("signal"))):
        return RED
    return GREY  # idle, done, exited cleanly


def yaml_task_names(root):
    """Top-level keys under `tasks:` in dekit.yaml (tiny parser, no PyYAML)."""
    names, inside, indent = [], False, None
    try:
        with open(os.path.join(root, "dekit.yaml")) as f:
            for line in f:
                stripped = line.rstrip("\n")
                if not stripped.strip() or stripped.lstrip().startswith("#"):
                    continue
                lead = len(stripped) - len(stripped.lstrip())
                if lead == 0:
                    inside = stripped.startswith("tasks:")
                    indent = None
                    continue
                if not inside:
                    continue
                if indent is None:
                    indent = lead
                if lead == indent:
                    m = re.match(r"\s*['\"]?([^'\":#]+)['\"]?\s*:", stripped)
                    if m:
                        names.append(m.group(1).strip())
    except OSError:
        pass
    return names


def git_worktrees(root):
    """[(path, branch_or_None)] for root's repo; first entry is the main one."""
    try:
        out = subprocess.run(
            ["git", "-C", root, "worktree", "list", "--porcelain"],
            capture_output=True, text=True, timeout=TIMEOUT,
        ).stdout
    except Exception:
        return [(root, None)]
    trees, path, branch = [], None, None
    for line in out.splitlines() + [""]:
        if line.startswith("worktree "):
            path, branch = line[9:], None
        elif line.startswith("branch "):
            branch = line[7:].removeprefix("refs/heads/")
        elif not line and path:
            trees.append((path, branch))
            path = None
    return trees or [(root, None)]


def short_branch(branch, path):
    if branch:
        m = TICKET_RE.search(branch)
        return m.group(0).upper() if m else branch.rsplit("/", 1)[-1]
    return os.path.basename(path.rstrip("/"))


def fit_branch(branch, limit=24):
    """Keep branches readable: ticket key + start of the title when too long."""
    if len(branch) <= limit:
        return branch
    m = TICKET_RE.search(branch)
    if m and len(m.group(0)) + 1 < limit:
        head = branch[: m.end()]
        return head if len(head) <= limit else m.group(0).upper() + "…"
    return branch[: limit - 1] + "…"


def created_at(path):
    """Worktree creation time: git writes <worktree>/.git once on `worktree add`."""
    try:
        st = os.stat(os.path.join(path, ".git"))
        return getattr(st, "st_birthtime", None) or st.st_mtime
    except OSError:
        return float("inf")


class Place:
    """A launchable dekit root: a project's main checkout or one of its worktrees."""

    def __init__(self, root, project, branch, worktree):
        self.root, self.project, self.branch, self.worktree = root, project, branch, worktree

    @property
    def bar_name(self):
        if self.worktree:
            return f"{self.project}@{short_branch(self.branch, self.root)}"
        return f"{self.project} ({fit_branch(self.branch)})" if self.branch else self.project

    @property
    def menu_name(self):
        if self.worktree:
            return "  " + short_branch(self.branch, self.root)
        return f"{self.project} ({fit_branch(self.branch)})" if self.branch else self.project


# ---------------------------------------------------------------- module

class Dekit(Module):
    name = "dekit"
    interval = 1.5

    def __init__(self):
        super().__init__()
        self._dekit = None
        self._tasks = {}  # root -> tasks, for running runners
        self._places = []  # ordered Place list (grouped by project)
        self._index_at = 0.0
        self._extra = {}  # realpath -> Place for running roots not in the index
        self._runner_pids = {}  # root -> runner pid
        self._killed = set()  # orphan runner pids already signalled
        self._menu_lock = threading.Lock()

    # -- discovery ------------------------------------------------------

    def _index(self):
        if time.time() - self._index_at < INDEX_TTL and self._places:
            return self._places
        places, seen = [], set()
        for pattern in PROJECT_GLOBS:
            for f in sorted(glob.glob(os.path.expanduser(pattern))):
                main = os.path.realpath(os.path.dirname(f))
                if main in seen:
                    continue
                project = os.path.basename(main)
                trees = git_worktrees(main)
                main_branch = next((b for p, b in trees if os.path.realpath(p) == main), None)
                places.append(Place(main, project, main_branch, False))
                seen.add(main)
                wts = []
                for path, branch in trees:
                    rp = os.path.realpath(path)
                    if rp in seen or not os.path.exists(os.path.join(rp, "dekit.yaml")):
                        continue
                    wts.append(Place(rp, project, branch, True))
                    seen.add(rp)
                # Oldest first, so a freshly created worktree lands at the bottom.
                wts.sort(key=lambda p: created_at(p.root))
                places.extend(wts)
        self._places, self._index_at = places, time.time()
        self._extra = {}  # re-resolve unknown roots with the index
        return places

    def _place(self, root):
        rp = os.path.realpath(root)
        for p in self._index():
            if p.root == rp:
                return p
        # Unknown root (main checkout outside PROJECT_GLOBS): if it is a git
        # worktree, still label it as <project>@<branch>. Cached per index.
        if rp not in self._extra:
            project = git_project_name(rp)
            if project:
                self._extra[rp] = Place(rp, project, git_branch(rp), True)
            else:
                self._extra[rp] = Place(rp, os.path.basename(rp.rstrip("/")) or rp, git_branch(rp), False)
        return self._extra[rp]

    # -- bar --------------------------------------------------------------

    def poll(self):
        dekit = find_dekit()
        if not dekit:
            if not getattr(self, "_warned", False):
                log("dekit binary not found (PATH, ~/.local/bin, ~/.nvm)")
                self._warned = True
            return [{"name": self.name, "full_text": f"{LABEL}: n/a", "color": GREY}]
        self._dekit = dekit
        runners = [r for r in run_json(dekit, ["runner", "list"]) if r.get("running") and r.get("root")]
        live = []
        for r in runners:
            if is_orphan(r):
                if r["pid"] not in self._killed:
                    self._killed.add(r["pid"])
                    log(f"killed orphaned runner {r['root']} pid={r['pid']}")
                    kill_tree(r["pid"], dekit)
            else:
                live.append(r)
        runners = live
        self._runner_pids = {r["root"]: r.get("pid") for r in runners if r.get("pid")}
        blocks = [{"name": self.name, "full_text": LABEL, "color": GREY}]
        all_tasks = {}
        for r in runners:
            root = r["root"]
            place = self._place(root)
            try:
                tasks = run_json(dekit, ["-C", root, "ls"]).get("tasks", [])
            except Exception:
                blocks.append(self._block(root, f"{html.escape(place.bar_name)}: <span foreground='{RED}'>?</span>"))
                continue
            all_tasks[root] = tasks
            for t in tasks:
                if t.get("state") in ("ready", "running"):
                    try:
                        screen = run_json(dekit, ["-C", root, "screen", t["path"]]).get("screen", "")
                        t["_build"] = build_state(screen)
                        t["_url"] = find_url(screen)
                    except Exception:
                        pass
            if all(task_color(t) == GREY for t in tasks):
                continue  # nothing active: keep the bar quiet
            # Project label + one block per task, glued together visually.
            blocks.append(self._block(root, html.escape(place.bar_name) + ":", glue=True))
            for k, t in enumerate(tasks):
                last = k == len(tasks) - 1
                blocks.append({
                    "name": f"{self.name}:task", "instance": f"{root}\t{t.get('path')}",
                    "full_text": task_label(t), "color": task_color(t),
                    **({} if last else {"separator": False, "separator_block_width": 6}),
                })
        self._tasks = all_tasks
        return blocks

    def _block(self, root, text, glue=False):
        b = {"name": self.name, "instance": root, "full_text": text, "markup": "pango"}
        if glue:
            b.update(separator=False, separator_block_width=6)
        return b

    def on_click(self, ev):
        name, inst, button = ev.get("name"), ev.get("instance"), ev.get("button")
        anchor = (ev.get("x", 0) - ev.get("relative_x", 0), ev.get("y", 0) - ev.get("relative_y", 0) - 2)
        if name == f"{self.name}:task" and inst:
            root, path = inst.split("\t", 1)
            if button in (1, 3):
                self._spawn_menu(self._task_menu, root, path, anchor)
        elif inst:  # project label
            if button == 1:
                self._attach(inst)
            elif button == 3:
                self._spawn_menu(self._project_menu, inst, anchor)
        elif button in (1, 3):  # SERVICE
            self._spawn_menu(self._main_menu, anchor)
        self.refresh()

    # -- actions ------------------------------------------------------------

    def _attach(self, root):
        dekit = self._dekit or find_dekit()
        if not dekit:
            return
        subprocess.Popen(
            ["i3-sensible-terminal", "-e", dekit, "-C", root, "attach"],
            env=dekit_env(dekit), cwd=root,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    def _run(self, root, *args):
        dekit = self._dekit or find_dekit()
        if not dekit:
            return
        try:
            out = subprocess.run(
                [dekit, "-C", root, *args], capture_output=True, text=True,
                timeout=ACTION_TIMEOUT, stdin=subprocess.DEVNULL, env=dekit_env(dekit), cwd=root,
            )
            if out.returncode != 0:
                log(f"dekit {' '.join(args)} in {root} failed: {out.stderr.strip()[-300:]}")
        except Exception as e:
            log(f"dekit {' '.join(args)} in {root} error: {e!r}")
        self.refresh()

    def _stop(self, root, target):
        """Stop tasks; once nothing is active any more, shut the runner down too."""
        self._run(root, "stop", target)
        dekit = self._dekit or find_dekit()
        if not dekit:
            return
        deadline = time.time() + 3
        while True:
            try:
                tasks = run_json(dekit, ["-C", root, "ls"]).get("tasks", [])
            except Exception as e:
                log(f"dekit ls after stop in {root} failed: {e!r}")
                return
            if all(task_color(t) == GREY for t in tasks):
                self._run(root, "down")
                return
            if time.time() > deadline:
                return  # something still running (dependency/restart): keep runner
            time.sleep(0.3)

    def _task_url(self, root, t):
        """URL printed by the task, else (only task running) a port it listens on."""
        if t.get("_url"):
            return t["_url"]
        if task_color(t) == GREY:
            return None
        active = [x for x in self._tasks.get(root, []) if task_color(x) != GREY]
        pid = self._runner_pids.get(root)
        if len(active) != 1 or not pid:
            return None  # can't tell which task owns which socket
        ports = listening_ports(descendants(pid) - {pid})
        return f"http://localhost:{ports[0]}" if ports else None

    @staticmethod
    def _open_url(url):
        for browser in BROWSER_CANDIDATES:
            exe = shutil.which(browser)
            if not exe:
                continue
            try:
                subprocess.Popen(
                    [exe, url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, start_new_session=True,
                )
                return
            except Exception as e:
                log(f"open {url} with {browser} failed: {e!r}")
        log(f"open {url} failed: none of {', '.join(BROWSER_CANDIDATES)} found in PATH")

    @staticmethod
    def _copy(text):
        for cmd in (["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            if shutil.which(cmd[0]):
                try:
                    subprocess.run(cmd, input=text, text=True, timeout=TIMEOUT)
                    return
                except Exception as e:
                    log(f"copy failed: {e!r}")
        log("copy failed: neither xclip nor xsel found")

    @staticmethod
    def _url_entries(url, label=""):
        # One row: "<label><copy icon>  URL"; the URL (to the row's end) opens it.
        return [{
            "buttons": True, "fill": True, "value": f"open\t{url}",
            "parts": [[label, None],
                      ["\uf0c5", None, f"copy\t{url}"], ["  ", None],
                      [url, BLUE, f"open\t{url}"]],
        }]

    def _handle_url(self, v):
        kind, _, url = v.partition("\t")
        if kind == "open":
            self._open_url(url)
            return True
        if kind == "copy":
            self._copy(url)
            return True
        return False

    # -- menus --------------------------------------------------------------

    def _popup(self, entries, anchor):
        """Show a popup; returns result dict or None."""
        out = subprocess.run(
            [sys.executable, POPUP, str(int(anchor[0])), str(int(anchor[1]))],
            input=json.dumps(entries), capture_output=True, text=True, timeout=120,
        )
        if out.returncode == 0 and out.stdout.strip():
            return json.loads(out.stdout)
        # rc=1 with no stderr is a plain dismiss; anything else (incl. the
        # popup's rc=2 startup failures) is an error worth logging.
        if out.returncode != 1 or out.stderr.strip():
            log(f"popup failed (rc={out.returncode}): {out.stderr.strip()[-300:]}")
        return None

    def _confirm(self, question, yes, anchor):
        r = self._popup([
            {"header": True, "parts": [[question, None]]},
            {"value": "yes", "parts": [[yes, RED]]},
            {"value": "no", "parts": [["Cancel", None]]},
        ], anchor)
        return bool(r and r["value"] == "yes")

    def _spawn_menu(self, fn, *args):
        def run():
            if not self._menu_lock.acquire(blocking=False):
                return  # a menu is already open
            try:
                fn(*args)
            except Exception as e:
                log(f"dekit menu error: {e!r}")
            finally:
                self._menu_lock.release()
            self.refresh()
        threading.Thread(target=run, daemon=True).start()

    @staticmethod
    def _sub_anchor(r):
        return (r["x"], r["y"])

    @staticmethod
    def _actions(color):
        """Actions (verb, color) that fit a task's state, most likely first."""
        if color == GREY:
            return [("start", GREEN)]
        if color == RED:
            return [("restart", None), ("stop", RED)]
        return [("stop", RED), ("restart", None)]

    @staticmethod
    def _buttons(btns, prefix=()):
        """One popup row of side-by-side buttons: btns = [(text, color, value)]."""
        parts = [list(p) for p in prefix]
        for k, (text, color, value) in enumerate(btns):
            if k:
                parts.append(["  │  ", GREY])
            parts.append([text, color, value])
        return {"buttons": True, "value": btns[0][2], "parts": parts}

    def _main_menu(self, anchor):
        places = self._index()
        running = dict(self._tasks)
        known = {p.root for p in places}
        places = list(places)
        for r in running:
            if os.path.realpath(r) in known:
                continue
            extra = self._place(r)
            # Nest unknown worktrees under their project when it is listed.
            idx = max((i for i, p in enumerate(places) if p.project == extra.project), default=None)
            if idx is None:
                places.append(extra)
            else:
                places.insert(idx + 1, extra)
            known.add(extra.root)
        width = max((len(p.menu_name) for p in places), default=0)
        entries = []
        for p in places:
            parts = [[p.menu_name.ljust(width + 2), None if not p.worktree else GREY]]
            for t in running.get(p.root, []):
                parts.append([task_label(t), task_color(t), f"task\t{p.root}\t{t.get('path')}"])
                parts.append([" ", None])
            entries.append({"value": f"proj\t{p.root}", "parts": parts})
        r = self._popup(entries, anchor)
        if not r:
            return
        kind, root, *rest = r["value"].split("\t")
        if kind == "task":
            self._task_menu(root, rest[0], self._sub_anchor(r))
        else:
            self._project_menu(root, self._sub_anchor(r))

    def _project_menu(self, root, anchor):
        place = self._place(root)
        tasks = self._tasks.get(root)
        entries = [{"header": True, "parts": [[place.bar_name, None]]}]
        console = {"value": "attach", "parts": [["Open console", None]]}
        # Same order as the task menu: URLs, actions, console, (shut down).
        if tasks is not None:  # runner is up
            for t in tasks:
                url = self._task_url(root, t)
                if url:
                    entries.extend(self._url_entries(url, task_label(t) + " "))
            # One row per task with the actions that fit its state.
            width = max((len(task_label(t)) for t in tasks), default=0)
            for t in tasks:
                c, path = task_color(t), t.get("path")
                label = [[task_label(t).ljust(width + 2), c]]
                entries.append(self._buttons(
                    [(v.capitalize(), col, f"{v}\t{path}") for v, col in self._actions(c)], label))
            alls = []
            if sum(task_color(t) == GREY for t in tasks) > 1:
                alls.append(("Start all", GREEN, "startall"))
            if sum(task_color(t) != GREY for t in tasks) > 1:
                alls.append(("Stop all", RED, "stopall"))
            if alls:
                entries.append(self._buttons(alls))
            entries.append(console)
            entries.append({"value": "down", "parts": [["Shut down runner", RED]]})
        else:  # runner down: offer tasks from dekit.yaml without starting it
            names = yaml_task_names(root)
            width = max((len(ALIASES.get(n, n)) for n in names), default=0)
            for n in names:
                label = [[ALIASES.get(n, n).ljust(width + 2), GREY]]
                entries.append(self._buttons([("Start", GREEN, f"start\t{n}")], label))
            if len(names) > 1:
                entries.append(self._buttons([("Start all", GREEN, "startall")]))
            entries.append(console)
        r = self._popup(entries, anchor)
        if not r:
            return
        v = r["value"]
        if self._handle_url(v):
            pass
        elif v == "attach":
            self._attach(root)
        elif v == "startall":
            self._run(root, "start", "**")
        elif v == "stopall":
            self._stop(root, "**")
        elif v == "down":
            self._run(root, "down")
        elif v.startswith("stop\t"):
            self._stop(root, v.split("\t", 1)[1])
        elif v.split("\t", 1)[0] in ("start", "restart"):
            self._run(root, *v.split("\t", 1))
        elif v.startswith("task\t"):
            self._task_menu(root, v.split("\t", 1)[1], self._sub_anchor(r))

    def _task_menu(self, root, path, anchor):
        place = self._place(root)
        t = next((t for t in self._tasks.get(root, []) if t.get("path") == path), {"path": path, "state": "idle"})
        color = task_color(t)
        label = task_label(t)
        url = self._task_url(root, t)
        port = re.search(r":(\d+)", url.split("//", 1)[-1]).group(0) if url else ""
        entries = [{"header": True, "parts": [[f"{place.bar_name} · ", None], [label, color],
                                              [f"  {t.get('state', '')}", GREY], [f"  {port}", BLUE]]}]
        if url:
            entries.extend(self._url_entries(url))
        if color == GREY:
            entries.append({"value": "start", "parts": [["Start", GREEN]]})
        else:
            entries.append(self._buttons([(v.capitalize(), col, v) for v, col in self._actions(color)]))
        entries.append({"value": "attach", "parts": [["Open console", None]]})
        r = self._popup(entries, anchor)
        if not r:
            return
        v = r["value"]
        if self._handle_url(v):
            pass
        elif v == "attach":
            self._attach(root)
        elif v == "stop":
            self._stop(root, path)
        elif v in ("start", "restart"):
            self._run(root, v, path)
