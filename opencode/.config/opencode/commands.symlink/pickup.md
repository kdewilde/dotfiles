---
description: Pick up a Jira ticket - if unassigned, assign to me, set story points to 0, remove PP label, move to In Progress, add to the active sprint, then hand off to /spawn (ticket defaults to current branch/worktree)
---

Load the `jira-workflow` skill first and follow its conventions (transition IDs, fixVersions, sprint via Agile REST API).

User arguments: `$ARGUMENTS`

Context (current git branch / worktree):
- Branch: !`git rev-parse --abbrev-ref HEAD 2>/dev/null`
- Worktree dir: !`basename "$(git rev-parse --show-toplevel 2>/dev/null || pwd)"`
- Me (JIRA_USER): !`echo "${JIRA_USER:-<unset>}"`

You only do the Jira part here. Branches, worktrees and the opencode session are handled by the spawn flow (Step 6). Never edit files in the spawned worktree from this session.

## Step 1 - Resolve the ticket key

- If `$ARGUMENTS` contains a ticket key (`[A-Za-z]+-\d+`, case-insensitive), use it (uppercased). The rest of `$ARGUMENTS` is task text for the spawned session.
- Otherwise extract the first `[A-Za-z]+-\d+` match from the branch name above, then from the worktree dir name (uppercase it, e.g. `feature-ndro-114-...` -> `NDRO-114`).
- If nothing matches, ask me for the ticket key and stop.
- Fetch it: `jira_getIssue(issueKey, fields: ["summary","status","assignee","fixVersions","sprint","customfield_10004","project","issuetype","labels","components","customfield_10222"])` (`customfield_10222` = Story Points). If it doesn't exist, report and stop.

## Step 2 - Assignment gate

Determine my Jira username: `$JIRA_USER`; if unset, resolve via `bitbucket_getUser`.

- **Unassigned** -> continue with Steps 3-6.
- **Assigned to anyone (including me)** -> change nothing. Show ticket key, summary, status and the current assignee (display name + username), then use the `question` tool:
  - "Take it over" -> assign to me, then Steps 3b-6
  - "Only spawn" -> skip Steps 3-5, go to Step 6
  - "Leave it" -> abort, change nothing
  Do not touch assignee, status or sprint until I answer.

## Step 3 - Assign to me

`jira_updateIssue(issueKey, customFields: { "assignee": { "name": "<me>" } })`.

## Step 3b - Set story points to 0

Story Points field: `customfield_10222` (not "Original/Adjusted/Remaining story points").

- Value is already `0` -> skip.
- Value is empty/null -> set it: `jira_updateIssue(issueKey, customFields: { "customfield_10222": 0 })`.
- Value is set to something else (e.g. 5) -> use the `question` tool: "<KEY> already has <n> story points. Set them to 0?"
  - "Set to 0" -> update as above
  - "Keep <n>" -> leave unchanged
- If Jira rejects the update (field not on the edit screen), report it and continue; don't abort the pickup.

## Step 3c - Remove the `PP` / `pp` label

- Match case-insensitively: any label equal to `pp` ignoring case (`PP`, `pp`, `Pp`, `pP`). If none -> skip.
- Otherwise set the labels to the current list without every such label, keeping every other label (no confirmation needed):
  `jira_updateIssue(issueKey, customFields: { "labels": [<current labels minus all case-insensitive "pp" matches>] })`
  (send `[]` if those were the only labels).
- If Jira rejects the update, report it and continue; don't abort the pickup.

## Step 4 - Transition to In Progress

- If status is already "In Progress", skip.
- Otherwise `jira_getTransitions` and pick the transition whose target status is "In Progress".
- If no fixVersion is set, discover one (unreleased) via `jira_getProjectVersions(projectKey, released: false)` and/or recent tickets in the project with a fixVersion (most common unreleased one). If it is ambiguous, ask me which one.
- Execute `jira_transitionIssue` (pass `fixVersions` when needed). If no transition to In Progress exists from the current status, report the available ones and ask me.

## Step 5 - Add to the correct sprint

Derive the sprint from the ticket, in this order:
1. Ticket already in an **active** sprint (sprint field with state ACTIVE) -> nothing to do.
2. Ticket in a **future/closed** sprint -> find the active sprint on the same board (`curl -s -H "Authorization: Bearer $JIRA_API_TOKEN" "https://$JIRA_HOST/rest/agile/1.0/sprint/<sprintId>"` gives `originBoardId`, then `/rest/agile/1.0/board/<boardId>/sprint?state=active`).
3. Otherwise find the boards that include the ticket's project (`/rest/agile/1.0/board?projectKeyOrId=<PROJECT>`) and their active sprints. If exactly one active sprint -> use it. If several, narrow down using teammates' tickets: `jira_searchIssues(jql: "project = <PROJECT> AND sprint in openSprints() AND assignee = <me>", fields: ["customfield_10004"])`, then same with label/component of the ticket. If still ambiguous, ask me to choose (list sprint names).

Add it:
```bash
curl -s -X POST "https://$JIRA_HOST/rest/agile/1.0/sprint/<sprintId>/issue" \
  -H "Authorization: Bearer $JIRA_API_TOKEN" -H "Content-Type: application/json" \
  -d '{"issues": ["<KEY>"]}'
```

## Step 6 - Summarize and hand off to spawn

1. Re-fetch the ticket and print a short summary: key, summary, assignee, status, story points, labels (PP removed?), fixVersion, sprint - noting which steps were skipped.
2. Read `~/.config/opencode/commands/spawn.md` and follow it exactly with the spawn request:
   `work on <KEY> <remaining $ARGUMENTS text>` plus any relevant context from this conversation (agreed scope, decisions, exceptions) appended to the prompt.
   - The `!` context lines in spawn.md are not expanded when read this way: resolve them yourself (`echo $HERDR_ENV $HERDR_WORKSPACE_ID $HERDR_PANE_ID`, `pwd`, `git rev-parse --show-toplevel`).
   - Do not do the work yourself. Report the spawn result and stop.
