---
description: Spawn a new opencode session in a herdr tab/pane/worktree and prompt it (e.g. /spawn in plan mode split <prompt>, /spawn ticket PROJ-123)
---

Spawn request: $ARGUMENTS

Context:
- HERDR_ENV=!`echo "${HERDR_ENV:-unset}"` workspace=!`echo "$HERDR_WORKSPACE_ID"` pane=!`echo "$HERDR_PANE_ID"`
- cwd=!`pwd` repo root=!`git rev-parse --show-toplevel 2>/dev/null || echo none`

You are a launcher. Do NOT do the requested work yourself; start a separate opencode session that does it, report, and stop.

## 1. Preconditions
If HERDR_ENV is not `1`, say you're not running inside herdr and stop. If the spawn request is empty, ask what to spawn and stop.

## 2. Parse the request (natural language)
Extract, then strip these meta-phrases from the prompt text:
- **Agent**: "plan mode"/"in plan"/"plan only" → `plan`. "build mode" or nothing → `build`. Any other named agent (e.g. "with informy") → that agent name.
- **Model** (optional): "with sonnet/opus/…" → pass `-m provider/model` only if you can resolve it unambiguously from `opencode models`; otherwise omit.
- **Location**:
  - default → new **tab** in cwd
  - "split"/"pane"/"next to me"/"side by side" → **split** the current pane (right if wide, down if narrow; check `herdr pane layout --pane "$HERDR_PANE_ID"`)
  - "worktree"/"new branch" or any Jira ticket → new **worktree**
  - "new workspace" (no worktree) → `herdr workspace create --cwd <cwd> --no-focus`
- **Ticket**: a Jira key like `PROJ-123`, or "ticket 123 for/in <project>" → resolve the key prefix via `$PROJECTS_MAP` (match by `name`/`jiraKey`, case-insensitive).
- **Prompt**: the remaining text, unchanged.

If something is genuinely ambiguous (e.g. unknown project name), ask ONE question; otherwise pick the sensible default.

## 3. Ticket / worktree preparation (only for worktree location)
- **With a ticket**: load the `ticket-pickup` skill and follow ONLY its Step 2 (branch name + base branch, project naming conventions) and its worktree-creation + node_modules steps. Fetch the ticket with `jira_getIssue` (summary, status, assignee). Make sure the worktree is created from the correct repo for that project (use projects.json `repoSlug`/`localDir` under `~/Projects` if cwd is a different repo).
  - If no prompt text remains, use: `Work on <KEY>: <summary>. Read the ticket with the Jira tools first, then propose an approach.`
  - Otherwise prefix the prompt with `Context: Jira ticket <KEY> (<summary>).`
  - Only if the ticket is unassigned, or not yet In Progress, ask the user (question tool) whether to also assign it / transition it to In Progress / add to sprint (per `ticket-pickup`/`jira-workflow`). Otherwise skip these side effects silently.
- **Without a ticket**: branch = `feature/<kebab-slug-of-prompt, max ~40 chars>` unless the user named one; base = repo default branch (`git symbolic-ref --short refs/remotes/origin/HEAD`, fallback current branch). `git fetch origin <base>` first.
- Create: `herdr worktree create --cwd <repo-root> --branch <branch> --base origin/<base> --label <short-label> --no-focus`. The herdr preseed hook runs automatically; if `node_modules` is still missing in the checkout, run `~/.config/herdr/plugins/preseed-worktree/preseed.sh <checkout_path>`.

## 4. Create the target (never steal focus)
Always pass `--no-focus`. Read IDs from JSON (never derive them):
- tab: `herdr tab create --cwd "<cwd>" --label "<short-label>" --no-focus` → `.result.tab.tab_id`, `.result.root_pane.pane_id`
- split: `herdr pane split --current --direction right|down --cwd "<cwd>" --no-focus` → `.result.pane.pane_id`
- worktree / workspace: use `.result.root_pane.pane_id` (and `.result.workspace.workspace_id`, plus the worktree checkout path)

`<short-label>`: ticket key if present, else 2–3 word slug of the prompt.

## 5. Launch opencode with the prompt
`opencode --prompt` auto-submits. Write the final prompt to a temp file to avoid quoting problems, then run it in the new pane:
```bash
f=$(mktemp /tmp/opencode/spawn-XXXX.txt); cat > "$f" <<'SPAWN_EOF'
<final prompt>
SPAWN_EOF
herdr pane run <pane_id> "opencode --agent <agent> [-m <model>] --prompt \"\$(cat $f)\""
```
Then verify (allow ~30s): `herdr pane read <pane_id> --source recent-unwrapped --lines 40` shows the prompt in the transcript and/or `esc interrupt`. Do not resend unless the session clearly started with an empty input and no turn.

## 6. Report and stop
One short summary: location (tab/pane/workspace id + label), branch/worktree path if any, agent, the prompt sent (first line), and `herdr agent focus <pane_id>` / `herdr tab focus <tab_id>` to jump there. Don't wait for the spawned session to finish.
