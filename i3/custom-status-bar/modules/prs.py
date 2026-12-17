"""PR status module for i3 statusbar.

Shows pull requests needing attention and PRs waiting for your review across
Bitbucket and GitHub.

Display:
  PR: ⚠ 1  👁 18  ✎ 2
  ⚠ attention (red if > 0), 👁 to review (0 = green, 5+ = yellow, 10+ = red),
  ✎ my PRs (blue if > 0). Ignored PRs are not counted.

Clicks:
  Left click on ⚠      → popup menu of PRs needing attention
  Left click on 👁      → popup menu of PRs to review (+ cleanup action)
  Left click on ✎      → popup menu of my PRs
  Left click on [ERROR] → popup with fetch error details
  (click a PR row to copy its URL; click the eye icon to ignore/count it)
  Right click         → re-capture shell environment and force refresh

Actions (in the popup menu):
  Clean up review inbox (non-FE) → scan Bitbucket PRs awaiting your review, list
  those that touch no front-end files, and (after confirmation) remove you as reviewer.
"""
import glob
import json
import os
import re
import shutil
import ssl
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import sys
import threading
import time

from .base import Module, log

GREEN = "#50fa7b"
YELLOW = "#f1fa8c"
RED = "#ff5555"
GREY = "#888888"
BLUE = "#8be9fd"
PURPLE = "#bd93f9"

CACHE_DIR = os.path.expanduser("~/.cache/dev-dashboard")
CACHE_FILE = os.path.join(CACHE_DIR, "prs.json")
POPUP = os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "popup.py")
DASHBOARD_DIR = os.path.expanduser("~/Projects/playground/dashboard")

TTL = 120  # seconds before triggering background refresh
STALE_THRESHOLD = 600  # seconds before data is considered too old
REFRESH_BACKOFF = 60  # seconds to wait before retrying after a failed refresh

IGNORE_FILE = os.path.join(CACHE_DIR, "prs-ignored.json")

WARN_THRESHOLD = int(os.environ.get("PRS_WARN", "5"))
CRIT_THRESHOLD = int(os.environ.get("PRS_CRIT", "10"))

EYE = "\uf06e"        # nf-fa-eye: counted
EYE_SLASH = "\uf070"  # nf-fa-eye_slash: ignored


def load_ignored():
    try:
        with open(IGNORE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    except Exception:
        return set()


def save_ignored(ignored):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = IGNORE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(sorted(ignored), f, indent=2)
        os.replace(tmp, IGNORE_FILE)
    except Exception as e:
        log(f"prs: failed to save ignore list: {e!r}")


def counted(prs, ignored):
    return sum(1 for pr in prs if pr.get("url") not in ignored)


def find_node():
    found = shutil.which("node")
    if found:
        return found
    home = os.path.expanduser("~")
    nvm = sorted(
        glob.glob(os.path.join(home, ".nvm/versions/node/*/bin/node")),
        key=os.path.getmtime,
        reverse=True,
    )
    for c in nvm:
        if os.access(c, os.X_OK):
            return c
    return None


FE_EXTENSIONS = re.compile(r"\.(html|ts|tsx|js|mjs|cjs|scss|css|less)$", re.IGNORECASE)
FE_CONFIGS = re.compile(
    r"(^|/)(package(-lock)?\.json|yarn\.lock|pnpm-lock\.yaml|angular\.json|nx\.json|"
    r"project\.json|tsconfig[^/]*\.json|\.npmrc|playwright\.config\.ts|"
    r"jest\.config\.[^/]+|karma\.conf\.js)$",
    re.IGNORECASE,
)
DEFAULT_BB_USER = os.environ.get("BITBUCKET_USER", "")


def is_fe_path(path):
    return bool("ngclient/" in path or FE_EXTENSIONS.search(path) or FE_CONFIGS.search(path))


def notify(title, body="", icon="dialog-information"):
    try:
        subprocess.Popen(
            ["notify-send", "-a", "dev-dashboard", "-i", icon, title, body],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


class BitbucketError(Exception):
    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


class Bitbucket:
    """Minimal Bitbucket Server REST client (stdlib only)."""

    def __init__(self, host, token):
        host = host.strip().rstrip("/")
        if not host.startswith("http"):
            host = "https://" + host
        self.base = host
        self.token = token
        self.ctx = ssl.create_default_context()
        self.ctx.check_hostname = False
        self.ctx.verify_mode = ssl.CERT_NONE
        self.username = None

    def request(self, method, path, params=None):
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, method=method)
        req.add_header("Authorization", f"Bearer {self.token}")
        req.add_header("Accept", "application/json")
        try:
            with urllib.request.urlopen(req, context=self.ctx, timeout=30) as resp:
                user = resp.headers.get("X-AUSERNAME")
                if user and not self.username:
                    self.username = user
                body = resp.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as e:
            raise BitbucketError(f"HTTP {e.code} for {method} {path}", e.code) from e

    def paged(self, path, params=None, limit=100):
        start = 0
        while True:
            p = dict(params or {})
            p.update({"start": start, "limit": limit})
            data = self.request("GET", path, p)
            yield from data.get("values", [])
            if data.get("isLastPage", True):
                return
            start = data.get("nextPageStart", start + limit)


def get_color(count):
    if count == 0:
        return GREEN
    if count >= CRIT_THRESHOLD:
        return RED
    if count >= WARN_THRESHOLD:
        return YELLOW
    return None  # default bar colour


class PRs(Module):
    name = "prs"
    interval = 5.0

    def __init__(self):
        super().__init__()
        self._captured_env = None
        self._refreshing = False
        self._next_refresh_at = 0.0  # backoff gate after a failed refresh
        self._refresh_lock = threading.Lock()
        self._menu_lock = threading.Lock()
        self._capture_env()

    def _capture_env(self):
        """Option A: run zsh -ic 'env -0' once to capture secrets and environment without hardcoding files."""
        try:
            out = subprocess.run(
                ["zsh", "-ic", "env -0"],
                capture_output=True,
                text=False,
                timeout=10,
                stdin=subprocess.DEVNULL,
            )
            if out.returncode == 0 and out.stdout:
                env = {}
                for item in out.stdout.split(b"\0"):
                    if not item:
                        continue
                    try:
                        k, v = item.decode("utf-8", errors="replace").split("=", 1)
                        if (
                            k.startswith("GITHUB_")
                            or k.startswith("GH_")
                            or k.startswith("BITBUCKET_")
                            or k.startswith("JIRA_")
                            or k.startswith("PRS_")
                            or k.startswith("NODE_")
                            or k.startswith("SSL_")
                            or k in ("PATH", "HOME", "USER", "SHELL")
                        ):
                            env[k] = v
                    except ValueError:
                        pass
                self._captured_env = env
                return
        except Exception as e:
            log(f"prs: env capture failed: {e!r}")
        if not self._captured_env:
            self._captured_env = dict(os.environ)

    def _trigger_background_refresh(self, force=False):
        if self._refreshing:
            return
        if not force and time.time() < self._next_refresh_at:
            return  # backing off after a failure; don't retry-storm every poll
        if not self._refresh_lock.acquire(blocking=False):
            return
        self._refreshing = True  # set before spawning, not inside the thread

        def run():
            ok = False
            try:
                node = find_node()
                if not node:
                    log("prs: node executable not found")
                    return
                env = dict(os.environ)
                if self._captured_env:
                    env.update(self._captured_env)
                # Ensure node directory is in PATH
                node_dir = os.path.dirname(node)
                env["PATH"] = node_dir + os.pathsep + env.get("PATH", "")

                cli_bin = os.path.join(DASHBOARD_DIR, "bin", "dashboard")
                if not os.path.exists(cli_bin):
                    log(f"prs: dashboard binary not found at {cli_bin}")
                    return

                result = subprocess.run(
                    [node, cli_bin, "--statusbar", "--refresh"],
                    capture_output=True,
                    text=True,
                    timeout=45,
                    stdin=subprocess.DEVNULL,
                    cwd=DASHBOARD_DIR,
                    env=env,
                )
                if result.returncode != 0:
                    log(f"prs: background refresh failed (rc={result.returncode}): "
                        f"{result.stderr.strip()[-300:]}")
                    return
                ok = True
            except Exception as e:
                log(f"prs: background refresh error: {e!r}")
            finally:
                self._refreshing = False
                if ok:
                    self._next_refresh_at = 0.0
                else:
                    self._next_refresh_at = time.time() + REFRESH_BACKOFF
                self._refresh_lock.release()
                if ok:
                    self.refresh()  # wake the loop once, with fresh data

        threading.Thread(target=run, daemon=True, name="prs-refresh").start()

    def poll(self):
        summary = None
        cache_age = STALE_THRESHOLD + 1

        if os.path.exists(CACHE_FILE):
            try:
                mtime = os.path.getmtime(CACHE_FILE)
                cache_age = time.time() - mtime
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    summary = json.load(f)
            except Exception as e:
                log(f"prs: failed to read cache: {e!r}")

        if summary is None or cache_age > TTL:
            self._trigger_background_refresh()

        if summary is None:
            return [
                {"name": self.name, "instance": "label", "full_text": "PR: …", "color": GREY}
            ]

        ignored = load_ignored()
        att_count = counted(summary.get("attention", []), ignored)
        rev_count = counted(summary.get("review", []), ignored)
        mine_count = counted(summary.get("authored", []), ignored)

        is_stale = cache_age > STALE_THRESHOLD
        label_color = GREY if is_stale else None
        att_color = GREY if is_stale else (RED if att_count > 0 else GREEN)
        rev_color = GREY if is_stale else get_color(rev_count)
        mine_color = GREY if is_stale else (BLUE if mine_count > 0 else GREY)

        blocks = [
            {
                "name": self.name,
                "instance": "label",
                "full_text": "PR:",
                "color": label_color or GREY,
                "separator": False,
                "separator_block_width": 6,
            },
            {
                "name": self.name,
                "instance": "attention",
                "full_text": f"⚠ {att_count}",
                "color": att_color,
                "separator": False,
                "separator_block_width": 8,
            },
            {
                "name": self.name,
                "instance": "review",
                "full_text": f"👁 {rev_count}",
                "color": rev_color,
                "separator": False,
                "separator_block_width": 8,
            },
            {
                "name": self.name,
                "instance": "mine",
                "full_text": f"✎ {mine_count}",
                "color": mine_color,
            },
        ]
        errors = summary.get("errors") or {}
        failed = [("GH" if src == "github" else "BB") for src, err in errors.items() if err]
        if failed:
            blocks[-1]["separator"] = False
            blocks[-1]["separator_block_width"] = 8
            blocks.append({
                "name": self.name,
                "instance": "error",
                "full_text": f"[ERROR {'/'.join(failed)}]",
                "color": RED,
            })
        for b in blocks:
            if b.get("color") is None:
                b.pop("color", None)
        return blocks

    def on_click(self, ev):
        button = ev.get("button")
        anchor = (
            ev.get("x", 0) - ev.get("relative_x", 0),
            ev.get("y", 0) - ev.get("relative_y", 0) - 2,
        )
        if button == 1:
            # Left click -> Open popup list
            inst = ev.get("instance")
            view = inst if inst in ("attention", "review", "mine", "error") else "inbox"
            self._spawn_menu(self._menu, anchor, view)
        elif button == 3:
            # Right click -> Re-capture env and force background refresh
            self._capture_env()
            self._trigger_background_refresh(force=True)

    @staticmethod
    def _popup_failed(out):
        """True if the popup produced no usable result; logs startup failures.

        rc=1 with empty stderr is a plain dismiss; the popup's rc=2 (e.g.
        tkinter unavailable) or any stderr output is an error worth logging.
        """
        if out.returncode == 2 or out.stderr.strip():
            log(f"prs: popup failed (rc={out.returncode}): {out.stderr.strip()[-300:]}")
            return True
        return out.returncode != 0 or not out.stdout.strip()

    def _spawn_menu(self, fn, *args):
        def run():
            if not self._menu_lock.acquire(blocking=False):
                return
            try:
                fn(*args)
            except Exception as e:
                log(f"prs: menu error: {e!r}")
            finally:
                self._menu_lock.release()
            self.refresh()

        threading.Thread(target=run, daemon=True).start()

    def _pr_row(self, pr, ignored, suffix_parts):
        url = pr.get("url")
        is_ignored = url in ignored
        src = pr.get("source")
        src_color = {"github": PURPLE, "jira": YELLOW}.get(src, BLUE)
        src_label = {"github": "GH", "jira": "JIRA"}.get(src, "BB")
        dim = GREY if is_ignored else None
        if pr.get("itemType") == "ticket":
            parts = [
                [f"{EYE_SLASH if is_ignored else EYE}  ", GREY if is_ignored else GREEN, f"toggle\t{url}"],
                [f"[{src_label}] ", GREY if is_ignored else src_color],
                [f"{pr.get('status', '')}: ", GREY],
                [pr.get("title", "")[:55], dim],
            ]
            parts += [[t, GREY if is_ignored else c] for t, c in suffix_parts]
            return {"value": f"open\tjira\t{url}", "parts": parts}
        parts = [
            [f"{EYE_SLASH if is_ignored else EYE}  ", GREY if is_ignored else GREEN, f"toggle\t{url}"],
            [f"[{src_label}] ", GREY if is_ignored else src_color],
            [f"#{pr.get('id')} ", dim],
            [f"{pr.get('repoSlug')}: ", GREY],
            [pr.get("title", "")[:45], dim],
        ]
        parts += [[t, GREY if is_ignored else c] for t, c in suffix_parts]
        return {"value": f"open\t{pr.get('source', 'bitbucket')}\t{url}", "parts": parts}

    def _section(self, entries, title, color, prs, ignored, suffix_fn):
        if not prs:
            return
        n = counted(prs, ignored)
        extra = f", {len(prs) - n} ignored" if n != len(prs) else ""
        entries.append({"header": True, "parts": [[f"── {title} ({n}{extra}) ──", color]]})
        for pr in prs:
            entries.append(self._pr_row(pr, ignored, suffix_fn(pr)))

    @staticmethod
    def _attention_suffix(pr):
        reasons = ", ".join(pr.get("attentionReasons") or [])
        return [[f" [{reasons}]", RED]] if reasons else []

    @staticmethod
    def _review_suffix(pr):
        age = pr.get("ageDays", 0)
        color = RED if age >= 5 else YELLOW if age >= 2 else GREY
        return [[f" {age}d ago", color]]

    @staticmethod
    def _mine_suffix(pr):
        out = [[f" {pr.get('approvalCount', 0)}/{pr.get('reviewersCount', 0)} ✓", GREY]]
        if pr.get("needsAttention"):
            out += PRs._attention_suffix(pr) or [[" [attention]", RED]]
        return out

    def _menu(self, anchor, view="inbox"):
        # Loop so toggling the eye re-opens the menu in place.
        while True:
            try:
                with open(CACHE_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                return
            ignored = load_ignored()

            # Drop ignore entries for PRs that no longer exist (only on a clean fetch).
            if not any((data.get("errors") or {}).values()):
                live = {pr.get("url") for k in ("attention", "review", "authored") for pr in data.get(k, [])}
                if ignored - live:
                    ignored &= live
                    save_ignored(ignored)

            entries = []
            for src, err in (data.get("errors") or {}).items():
                if err:
                    name = {"github": "GitHub", "jira": "Jira"}.get(src, "Bitbucket")
                    entries.append({"header": True, "parts": [[f"[ERROR] {name}: {str(err)[:80]}", RED]]})
            if view == "error":
                if not entries:
                    entries.append({"header": True, "parts": [["No errors.", GREEN]]})
                entries.append({"header": True, "parts": [["Right-click the bar to re-capture env and refresh.", GREY]]})
            elif view == "attention":
                attention = data.get("attention", [])
                entries.append({"header": True, "parts": [["Tickets & Pull Requests", None]]})
                self._section(entries, "Needs Attention", YELLOW, attention, ignored, self._attention_suffix)
                if not attention:
                    entries.append({"header": True, "parts": [["Nothing needs attention.", GREEN]]})
            elif view == "review":
                review = data.get("review", [])
                entries.append({"header": True, "parts": [["Pull Requests", None]]})
                self._section(entries, "Waiting For Review", BLUE, review, ignored, self._review_suffix)
                if not review:
                    entries.append({"header": True, "parts": [["No PRs waiting for your review.", GREEN]]})
                entries.append({"header": True, "parts": [["── Actions ──", PURPLE]]})
                entries.append({"value": "cleanup", "parts": [["🧹 Clean up review inbox (non-FE)", None]]})
            elif view == "mine":
                mine = data.get("authored", [])
                entries.append({"header": True, "parts": [["My Pull Requests", None]]})
                self._section(entries, "Open", BLUE, mine, ignored, self._mine_suffix)
                if not mine:
                    entries.append({"header": True, "parts": [["No open PRs authored by you.", GREEN]]})
            else:
                attention = data.get("attention", [])
                review = data.get("review", [])
                entries.append({"header": True, "parts": [["Pull Requests", None]]})
                self._section(entries, "Needs Attention", YELLOW, attention, ignored, self._attention_suffix)
                self._section(entries, "Waiting For Review", BLUE, review, ignored, self._review_suffix)
                if not attention and not review:
                    entries.append({
                        "header": True,
                        "parts": [["All clean! Nothing requires attention or review.", GREEN]],
                    })
                entries.append({"header": True, "parts": [["── Actions ──", PURPLE]]})
                entries.append({"value": "cleanup", "parts": [["🧹 Clean up review inbox (non-FE)", None]]})
            entries.append({
                "header": True,
                "parts": [[f"{EYE} counted  {EYE_SLASH} ignored – click the eye to toggle", GREY]],
            })

            out = subprocess.run(
                [sys.executable, POPUP, str(int(anchor[0])), str(int(anchor[1]))],
                input=json.dumps(entries),
                capture_output=True,
                text=True,
                timeout=120,
            )
            if self._popup_failed(out):
                return
            try:
                val = json.loads(out.stdout).get("value", "")
            except Exception:
                return

            if val.startswith("toggle\t"):
                url = val.split("\t", 1)[1]
                ignored.symmetric_difference_update({url})
                save_ignored(ignored)
                self.refresh()
                continue
            if val == "cleanup":
                self._cleanup_review_inbox(anchor)
                return
            if val.startswith("open\t"):
                _, source, url = val.split("\t", 2)
                self._copy_url(source, url)
            return

    def _copy_url(self, source, url):
        try:
            cp = subprocess.Popen(["xclip", "-selection", "clipboard"],
                                  stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
            cp.communicate(input=url.encode("utf-8"))
        except Exception:
            try:
                cp = subprocess.Popen(["xsel", "-b", "-i"],
                                      stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)
                cp.communicate(input=url.encode("utf-8"))
            except Exception as e:
                log(f"prs: failed to copy PR URL: {e!r}")
                return
        src_name = {"github": "GitHub", "jira": "Jira"}.get(source, "Bitbucket")
        notify(f"{src_name} {'ticket' if source == 'jira' else 'PR'} URL Copied", url, "clipboard")

    # ------------------------------------------------------------------
    # Review inbox clean-up (mirrors bitbucket-workflow skill FE filter)
    # ------------------------------------------------------------------

    def _bitbucket(self):
        env = dict(os.environ)
        if self._captured_env:
            env.update(self._captured_env)
        host = env.get("BITBUCKET_HOST")
        token = env.get("BITBUCKET_API_TOKEN")
        if not host or not token:
            notify("PR clean-up", "BITBUCKET_HOST / BITBUCKET_API_TOKEN not set", "dialog-error")
            return None, env
        return Bitbucket(host, token), env

    @staticmethod
    def _pr_ref(pr):
        repo = pr.get("toRef", {}).get("repository", {})
        return repo.get("project", {}).get("key"), repo.get("slug")

    def _scan_non_fe(self, bb):
        """Return (non_fe_candidates, total_scanned, errors)."""
        inbox = list(bb.paged("/rest/api/1.0/inbox/pull-requests", {"role": "REVIEWER"}))
        notify("PR clean-up", f"Scanning {len(inbox)} PR(s) awaiting your review…")

        def check(pr):
            key, slug = self._pr_ref(pr)
            path = f"/rest/api/1.0/projects/{key}/repos/{slug}/pull-requests/{pr['id']}/changes"
            files = [
                (c.get("path") or {}).get("toString", "")
                for c in bb.paged(path, limit=1000)
            ]
            return pr, files

        candidates, errors = [], []
        with ThreadPoolExecutor(max_workers=8) as pool:
            futures = [pool.submit(check, pr) for pr in inbox]
            for fut in futures:
                try:
                    pr, files = fut.result()
                except Exception as e:  # never treat a failed lookup as non-FE
                    errors.append(str(e))
                    continue
                if files and not any(is_fe_path(f) for f in files):
                    candidates.append((pr, files))
        return candidates, len(inbox), errors

    def _cleanup_review_inbox(self, anchor):
        bb, _ = self._bitbucket()
        if not bb:
            return
        try:
            candidates, total, errors = self._scan_non_fe(bb)
        except BitbucketError as e:
            hint = " – check BITBUCKET_API_TOKEN" if e.status == 401 else ""
            notify("PR clean-up failed", f"{e}{hint}", "dialog-error")
            return
        except Exception as e:
            log(f"prs: cleanup scan error: {e!r}")
            notify("PR clean-up failed", repr(e), "dialog-error")
            return

        if not candidates:
            extra = f" ({len(errors)} lookup error(s))" if errors else ""
            notify("PR clean-up", f"Nothing to clean up – all {total} PR(s) touch front-end code{extra}.")
            return

        entries = [{
            "header": True,
            "parts": [[f"Non-FE PRs awaiting your review ({len(candidates)}/{total})", YELLOW]],
        }]
        for pr, files in candidates:
            key, slug = self._pr_ref(pr)
            exts = Counter(os.path.splitext(f)[1] or os.path.basename(f) for f in files)
            top = ", ".join(e for e, _ in exts.most_common(3))
            entries.append({
                "header": True,
                "parts": [
                    [f"{key}/{slug} ", GREY],
                    [f"#{pr['id']} ", None],
                    [pr.get("title", "")[:45], None],
                    [f" — {len(files)} files ({top})", GREY],
                ],
            })
        if errors:
            entries.append({
                "header": True,
                "parts": [[f"{len(errors)} PR(s) skipped due to lookup errors", RED]],
            })
        entries.append({"value": "confirm", "parts": [[f"Remove me from all {len(candidates)}", RED]]})
        entries.append({"value": "cancel", "parts": [["Cancel", None]]})

        out = subprocess.run(
            [sys.executable, POPUP, str(int(anchor[0])), str(int(anchor[1]))],
            input=json.dumps(entries),
            capture_output=True,
            text=True,
            timeout=300,
        )
        if self._popup_failed(out):
            return
        try:
            if json.loads(out.stdout).get("value") != "confirm":
                return
        except Exception:
            return

        user_slug = (bb.username or DEFAULT_BB_USER).lower()
        removed, failed = [], []
        for pr, _ in candidates:
            key, slug = self._pr_ref(pr)
            path = (
                f"/rest/api/1.0/projects/{key}/repos/{slug}/pull-requests/{pr['id']}"
                f"/participants/{urllib.parse.quote(user_slug)}"
            )
            try:
                bb.request("DELETE", path)
                removed.append(f"{slug}#{pr['id']}")
            except Exception as e:
                log(f"prs: failed to remove reviewer from {slug}#{pr['id']}: {e!r}")
                failed.append(f"{slug}#{pr['id']}")

        body = ", ".join(removed)
        if failed:
            body += f"\nFailed: {', '.join(failed)}"
        notify(
            f"Removed from {len(removed)}/{len(candidates)} PR(s)",
            body,
            "dialog-warning" if failed else "dialog-information",
        )
        self._trigger_background_refresh()
