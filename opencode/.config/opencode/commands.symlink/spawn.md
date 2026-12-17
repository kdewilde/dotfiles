---
description: Spawn a new opencode session in a herdr tab/pane/worktree and prompt it in plan mode (e.g. /spawn split <prompt>, /spawn PROJ-123 = worktree + shell only, /spawn work on PROJ-123)
---

Spawn request: $ARGUMENTS

Context:
- HERDR_ENV=!`echo "${HERDR_ENV:-unset}"` workspace=!`echo "$HERDR_WORKSPACE_ID"` pane=!`echo "$HERDR_PANE_ID"`
- cwd=!`pwd` repo root=!`git rev-parse --show-toplevel 2>/dev/null || echo none`

You are a launcher. Do NOT do the requested work yourself; start a separate opencode session that does it, report, and stop.

## 1. Preconditions
If HERDR_ENV is not `1`, say you're not running inside herdr and stop. If the spawn request is empty, ask what to spawn and stop. If this launcher session is in plan (read-only) mode, report the parsed plan, say you'll launch once switched to build mode, and stop before creating anything.

## 2. Parse the request (natural language)
Extract, then strip these meta-phrases from the prompt text:
- **Agent**: ALWAYS `plan`. Strip any agent/mode phrases ("plan mode", "build mode", "with informy", …) from the prompt, but still launch with `--agent plan`.
- **Model** (optional): "with sonnet/opus/…" → pass `-m provider/model` only if you can resolve it unambiguously from `opencode models`; otherwise omit.
- **Location**:
  - default → new **tab** in cwd
  - "split"/"pane"/"next to me"/"side by side" → **split** the current pane (right if wide, down if narrow; check `herdr pane layout --pane "$HERDR_PANE_ID"`)
  - "worktree"/"new branch" or any Jira ticket → new **worktree**
  - "new workspace" (no worktree) → `herdr workspace create --cwd <cwd> --no-focus`
- **Ticket**: a Jira key like `PROJ-123`, or "ticket 123 for/in <project>" → resolve the key prefix via `$PROJECTS_MAP` (match by `name`/`jiraKey`, case-insensitive).
- **Prompt**: the remaining text, unchanged.
- **Prompt intent**: launch opencode ONLY if task text remains or the user explicitly asks to work ("work on", "start", "implement", "fix", "review", …). Agent/model words alone don't count. Otherwise it's **shell only**: create the target, skip §5, and leave the pane as a plain shell. Never invent a default prompt.

If something is genuinely ambiguous (e.g. unknown project name), ask ONE question; otherwise pick the sensible default.

## 3. Ticket / worktree preparation (only for worktree location)
- **Existing work first (always, before choosing a branch name)**: `git worktree list | grep -i <KEY>`, then look up branches on the actual remote host (`git remote get-url origin`):
  - `github.com` → `gh api "repos/<owner>/<repo>/branches?per_page=100" --paginate -q '.[].name' | grep -i <KEY>`
  - Bitbucket (bitbucket/`git.*` host, `scm/<PROJ>/<repo>` path) → Bitbucket REST `rest/api/latest/projects/<PROJ>/repos/<repo>/branches?filterText=<KEY>` (or the bitbucket MCP tools)
  - other host or lookup failure → `git ls-remote --heads origin | grep -i <KEY>`
  Then `git fetch origin <branch>` for the match. Several matches → ask ONE question.
  - Worktree already exists → reuse it: open a tab/split there (§4) instead of creating a new worktree.
  - Remote branch exists → reuse that branch name (do not invent a new one). `herdr worktree create --branch <name>` may create a fresh local branch from the default base instead of checking out the remote one, so after creating, verify `git -C <checkout> rev-parse HEAD` equals `git rev-parse origin/<branch>`. If not (and `git -C <checkout> status --short` is clean): `git -C <checkout> reset --hard origin/<branch> && git -C <checkout> branch -u origin/<branch>`. Do this BEFORE launching opencode.
  - Ticket is In Review, or assigned to someone else with an existing branch → ask ONE question: review / rework / fresh branch. For review use the prompt `Context: Jira ticket <KEY> (<summary>), currently In Review. Review the changes on this branch vs <remote>/<base> and summarise them.`
- **With a ticket** (no existing worktree or remote branch) → new branch:
  - Fetch the ticket with `jira_getIssue` (summary, issuetype, labels, project). Read-only: spawn never assigns, transitions or changes sprints (that's `/pickup`).
  - Branch name: follow the `jira-workflow` skill → "Create a Branch" (prefix by type/Hotfix label, `<KEY>-<kebab summary, max 60 chars>`).
  - Base branch: look up the project's `defaultBranch` in `$PROJECTS_MAP`. If it is `master` → always `origin/master`. Otherwise label `Hotfix` → `origin/master`, label `RC-fix` → `origin/RC`, else `origin/<defaultBranch>`.
  - Create the worktree in the correct repo for that project (`$PROJECTS_MAP` `repoSlug`/`localDir` under `~/Projects` if cwd is a different repo).
  - If launching a prompt (see Prompt intent), prefix it with `Context: Jira ticket <KEY> (<summary>).` If shell only, send nothing.
- **Without a ticket**: branch = `feature/<kebab-slug-of-prompt, max ~40 chars>` unless the user named one; base = repo default branch (`git symbolic-ref --short refs/remotes/origin/HEAD`; this is often unset, so fall back to `master`/`main` if present on origin, else the current branch). `git fetch origin <base>` first.
- **Remotes in prompts**: only reference remotes that exist (`git remote`). E.g. in andromeda `origin` IS the GitHub repo and there is no `github` remote, so say `origin/master`, not `github/master`.
- Create: `herdr worktree create --cwd <repo-root> --branch <branch> --base origin/<base> --label <short-label> --no-focus`. The herdr preseed hook runs automatically; if `node_modules` is still missing in the checkout, run `~/.config/herdr/plugins/preseed-worktree/preseed.sh <checkout_path>`.

## 4. Create the target (never steal focus)
Always pass `--no-focus`. Read IDs from JSON (never derive them):
- tab: `herdr tab create --cwd "<cwd>" --label "<short-label>" --no-focus` → `.result.tab.tab_id`, `.result.root_pane.pane_id`
- split: `herdr pane split --current --direction right|down --cwd "<cwd>" --no-focus` → `.result.pane.pane_id`
- worktree / workspace: use `.result.root_pane.pane_id` (and `.result.workspace.workspace_id`, plus the worktree checkout path)

`<short-label>`: ticket key if present, else 2–3 word slug of the prompt.

## 5. Launch opencode with the prompt (skip entirely when shell only)
Only launch once the target is final: checkout on the right commit, `node_modules` present. Never modify the checkout while the spawned session runs.

`opencode --prompt` auto-submits. Write the final prompt to a temp file to avoid quoting problems, then run it in the new pane:
```bash
f=$(mktemp /tmp/opencode/spawn-XXXX.txt); cat > "$f" <<'SPAWN_EOF'
<final prompt>
SPAWN_EOF
herdr pane run <pane_id> "opencode --agent plan [-m <model>] --prompt \"\$(cat $f)\""
```
Then verify (allow ~30s): `herdr pane read <pane_id> --source recent-unwrapped --lines 40` shows the prompt in the transcript and/or `esc interrupt`. Do not resend unless the session clearly started with an empty input and no turn.
If you must relaunch: stop the old session first (`herdr pane send-keys <pane_id> Escape`, then `C-c` twice), confirm it exited (`ps -eo pid,lstart,args | grep "[o]pencode --agent"` shows no old process for that prompt, pane shows a shell), then resend.

## 6. Report and stop
One short summary: location (tab/pane/workspace id + label), branch/worktree path + upstream + HEAD commit if any, agent and the prompt sent (first line) — or "shell only, no prompt sent", and `herdr agent focus <pane_id>` / `herdr tab focus <tab_id>` to jump there. Don't wait for the spawned session to finish.
