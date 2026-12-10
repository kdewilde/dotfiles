---
name: ticket-pickup
description: Pick up a Jira ticket end-to-end — fetch ticket info, create a git branch in a new Herdr worktree, assign ticket, transition to In Progress, add to sprint, and link node_modules. Use when user says "pick up <TICKET>", "create worktree for <TICKET>", "start work on <TICKET>", or mentions picking up a ticket.
---

# Ticket Pickup Workflow

Automates picking up a Jira ticket and creating an isolated Herdr worktree-backed workspace for it.

## Prerequisites

- `HERDR_ENV=1` (Must be running inside a Herdr-managed pane)
- `JIRA_API_TOKEN` set in environment
- `JIRA_HOST` and `JIRA_USER` set in environment
- `PROJECTS_MAP` pointing to the local project map (JSONC; holds `defaultBranch` per project). If missing, ask the user for the base branch.

Verify Herdr environment:
```bash
test "${HERDR_ENV:-}" = 1
```

## Step 1: Fetch Jira Ticket Details

Query the Jira REST API:
```bash
curl -s -H "Authorization: Bearer $JIRA_API_TOKEN" \
  "https://${JIRA_HOST}/rest/api/2/issue/<TICKET-KEY>?fields=summary,issuetype,labels,project"
```

Extract:
- `summary`: Issue summary title
- `issuetype.name`: Issue type (Bug, Story, Technical Improvement, etc.)
- `labels`: Array of labels (check for `Hotfix`, `RC-fix`)
- `project.key`: Project key (look it up in `$PROJECTS_MAP`)

## Step 2: Determine Branch Name & Base Branch

### Branch Name Format
```
<prefix>/<TICKET-KEY>-<kebab-case-summary>
```

1. **Prefix:**
   - If labels include `Hotfix` -> `hotfix/`
   - If issue type is `Bug` -> `bugfix/`
   - Otherwise -> `feature/`
2. **Summary slug:**
   - Lowercase entire summary
   - Replace spaces and special characters with hyphens (`-`)
   - Remove characters that are not alphanumeric or hyphens
   - Collapse consecutive hyphens into a single hyphen
   - Trim leading/trailing hyphens
   - Truncate summary part to max 60 characters at the last full word boundary
   - Ticket key itself does NOT count toward the 60-character limit

### Base Branch
Look up the project's `defaultBranch` in `$PROJECTS_MAP`.
- If `defaultBranch` is `master` (no `blessed` flow): always `origin/master`
- Otherwise:
  - If label `Hotfix` -> `origin/master`
  - If label `RC-fix` -> `origin/RC`
  - Otherwise default -> `origin/<defaultBranch>` (usually `blessed`)

## Step 3: Update Jira Ticket

### 3.1 Assign Ticket
Assign to current user (default `$JIRA_USER`):
```bash
curl -s -X PUT "https://${JIRA_HOST}/rest/api/2/issue/<TICKET-KEY>/assignee" \
  -H "Authorization: Bearer $JIRA_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"name\": \"$JIRA_USER\"}"
```

### 3.2 Transition to In Progress
Get available transitions:
```bash
curl -s -H "Authorization: Bearer $JIRA_API_TOKEN" \
  "https://${JIRA_HOST}/rest/api/2/issue/<TICKET-KEY>/transitions?expand=transitions.fields"
```

Find the transition leading to status category or name `In Progress` (often named "To Progress" or "Start Progress", often `$JIRA_TRANSITION_START`, but varies per project).

If `fixVersions` is required by the transition screen, find the latest unreleased version for that project and supply it:
```bash
curl -s -X POST "https://${JIRA_HOST}/rest/api/2/issue/<TICKET-KEY>/transitions" \
  -H "Authorization: Bearer $JIRA_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"transition": {"id": "<TRANSITION_ID>"}, "fields": {"fixVersions": [{"id": "<VERSION_ID>"}]}}'
```

If not required:
```bash
curl -s -X POST "https://${JIRA_HOST}/rest/api/2/issue/<TICKET-KEY>/transitions" \
  -H "Authorization: Bearer $JIRA_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"transition": {"id": "<TRANSITION_ID>"}}'
```

### 3.3 Add to Active Sprint
Find the active open sprint for the project:
```bash
curl -s -H "Authorization: Bearer $JIRA_API_TOKEN" \
  "https://${JIRA_HOST}/rest/api/2/search?jql=project=<PROJECT>+AND+sprint+in+openSprints()&fields=customfield_10225,sprint&maxResults=1"
```

Extract the sprint ID (e.g. from `customfield_10225` `id=<SPRINT_ID>`), then add the issue:
```bash
curl -s -X POST "https://${JIRA_HOST}/rest/agile/1.0/sprint/<SPRINT_ID>/issue" \
  -H "Authorization: Bearer $JIRA_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"issues": ["<TICKET-KEY>"]}'
```

## Step 4: Create Herdr Worktree

1. Fetch latest base ref:
```bash
git fetch origin <base_branch>
```

2. Create the worktree and workspace via Herdr:
```bash
herdr worktree create \
  --cwd <REPO_ROOT> \
  --branch <BRANCH_NAME> \
  --base origin/<base_branch> \
  --label "<TICKET-KEY>"
```
*(By omitting `--path`, Herdr creates the checkout under `~/.herdr/worktrees/<repo>/...`)*

Parse JSON output to get the created workspace ID and worktree checkout path:
- Workspace ID: `.result.workspace.workspace_id`
- Worktree Path: `.result.worktree.checkout_path`

## Step 5: Link node_modules

To save disk space and skip lengthy `npm install`, symlink `node_modules` from the primary repository root if present:
```bash
if [ -d "<REPO_ROOT>/node_modules" ]; then
  ln -s "<REPO_ROOT>/node_modules" "<WORKTREE_PATH>/node_modules"
fi
```

## Step 6: Confirmation Summary

Report back to the user:
- Jira ticket updated: Assigned, Status, Sprint
- Branch created and base branch used
- Herdr workspace ID and worktree path
