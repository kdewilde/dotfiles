---
name: renovate-workflow
description: Discover, consolidate, and orchestrate Renovate dependency security updates end-to-end — filter frontend package.json PRs, align Angular & Nx ecosystems, track via Jira tickets, update commit messages, and execute sequentially via Herdr
license: Apache-2.0
compatibility: opencode
metadata:
  category: dependency-management
  tools: bitbucket, jira, herdr, git
  languages: typescript, json, python
---

# Skill: renovate-workflow

## What I Do

I manage the complete lifecycle of frontend Renovate Bot dependency security updates across monorepos and multi-project repositories.

Renovate often generates fragmented, isolated PRs for individual packages (e.g. updating `@angular/router` alone or `nx` alone). Merging these independently causes version mismatches, broken peer dependencies, and failed builds. Furthermore, firing off parallel upgrades across multiple projects simultaneously exhausts local CPU and memory.

This skill provides a structured, automated workflow to:
1. **Discover & Filter Renovate PRs:** Scan review inboxes or repositories and **filter strictly for frontend changes** in `package.json`, completely ignoring backend (Maven, Gradle, Java) PRs.
2. **Consolidate Ecosystem Versions:** Synchronize all core `@angular/*`, CDK, Material, CLI, and Nx packages to aligned, compatible version tracks.
3. **Track via Jira (Delegated to `jira-workflow`):** Create tracking tickets using the shared project mapping (`$PROJECTS_MAP`), document all CVEs and package changes in the ticket description, transition to In Progress with fix versions, enforce `<TICKET-KEY>` in the commit message on `blessed`, and transition to Closed as Done.
4. **Orchestrate Sequentially via Herdr:** Launch and monitor dedicated `opencode` agents one project at a time in Herdr workspaces, avoiding system thrashing while automating handoffs from one repository to the next.

---

## When to Use Me

Use me when:
- The user asks to "check/list renovate PRs" or "handle renovate PRs"
- Dependency security updates (e.g., Nx CVEs, Angular DoS, Axios vulnerabilities) have arrived from Renovate
- Updating multiple frontend projects to synchronized Angular / Nx tracks
- Automating sequential execution across Herdr workspaces with tracking Jira tickets

---

## Prerequisites & Environment Variables

| Variable | Required | Description |
|---|---|---|
| `BITBUCKET_API_TOKEN` | Yes | Bearer token for Bitbucket REST API |
| `BITBUCKET_HOST` | Yes | Bitbucket host (e.g. `bitbucket.example.com`) |
| `JIRA_API_TOKEN` | Yes | Bearer token for Jira REST API |
| `JIRA_HOST` | Yes | Jira host (e.g. `jira.example.com`) |
| `JIRA_TRANSITION_START` / `JIRA_TRANSITION_DONE` | No | Transition IDs for In Progress / Closed as Done |
| `PROJECTS_MAP` | Yes | Path to the project map (JSONC) |
| `HERDR_ENV` | Yes | Must be `1` when orchestrating through Herdr |

### Shared Projects Mapping File
Repository slugs, Jira project keys, and default base branches are centrally defined in:
the local-only JSONC file at `$PROJECTS_MAP` (git-ignored; template: `~/.config/opencode/skills/shared/projects.example.jsonc`). `renovate-workflow`, `jira-workflow`, `ticket-pickup` and `/spawn` all read it. The orchestrator does not.

---

## Workflow 1: Discover & Filter Renovate PRs (Frontend Only)

### Step 1.1: Query Review Inbox or Project Repositories
Use `bitbucket_getInboxPullRequests` to fetch open PRs awaiting review, or query specific repositories via `bitbucket_getPullRequests`.

Filter candidate PRs by:
- Author type `SERVICE` or display name containing `Renovate` / `Access Token User`
- Source branch starting with `renovate/`
- Description containing `renovatebot.com`

### Step 1.2: Strict Frontend Filter (`package.json`)
For each candidate PR, call `bitbucket_getPullRequestChanges(projectKey, repositorySlug, pullRequestId)`.

**Inclusion Rule:**
- At least one changed file matches `package.json` or `package-lock.json` (either at repo root or in `ngclient/`).

**Exclusion Rule (Ignore Backend PRs):**
- PRs touching only `pom.xml`, `build.gradle`, Gradle wrapper files, Java, or backend dependencies (e.g., `jackson`, `spring`, `docx4j`, `postgresql`).
- Discard backend PRs from frontend consolidation plans.

---

## Workflow 2: Ecosystem Version Consolidation Rules

When a Renovate PR requests a security bump for an isolated package, determine the target version line and align the entire ecosystem:

### Rule 2.1: Synchronized Core Angular Packages
All core `@angular/*` packages within a project must be pinned to the exact same version string:
- `@angular/animations`
- `@angular/common`
- `@angular/compiler`
- `@angular/compiler-cli`
- `@angular/core`
- `@angular/forms`
- `@angular/platform-browser`
- `@angular/platform-browser-dynamic`
- `@angular/router`

### Rule 2.2: Aligned Ecosystem Packages
- **Material & CDK:** `@angular/cdk`, `@angular/material`, `@angular/material-luxon-adapter` (align to the same release or the matching minor line).
- **CLI & Devkit:** `@angular/cli`, `@angular/build`, `@angular-devkit/core`, `@angular-devkit/schematics`, `@schematics/angular`.
- **SSR (if present):** `@angular/ssr`, `@angular/platform-server`.

### Rule 2.3: Nx Ecosystem Alignment
When patching `nx` for security advisories (e.g. CVE-2026-104854 / CVE-2026-104853):
- Upgrade `nx` and all sibling `@nx/*` packages (`@nx/angular`, `@nx/eslint`, `@nx/jest`, `@nx/js`, `@nx/workspace`, `@nx/cypress`, `@nx/devkit`, `@nx/plugin`) to the identical patched version:
  - Nx v23 line: `23.2.1`
  - Nx v22 line: `22.7.10`

### Rule 2.4: Nexus Registry Verification
Always verify that target versions are published and available in the internal Nexus registry (`$NEXUS_URL`) before applying changes:
```bash
npm view @angular/core@<target-version> version
```

---

## Workflow 3: Jira Tracking & Commit Standards

Rely on the `jira-workflow` skill and `$PROJECTS_MAP` for Jira operations.

### Step 3.1: Resolve Jira Project Key
Look up the repository slug (or `localDir`) in the project map at `$PROJECTS_MAP` (JSONC, local-only) and use its `jiraKey`. If the map is missing or the repo isn't listed, ask the user.

### Step 3.2: Create the Jira Ticket
Create an issue via `jira_jira_createIssue`:
- **Issue Type:** `Technical Improvement` (`11800`) or `Bug` (`1`)
- **Labels:** `["technical"]` (or team label `PP`)
- **Summary:** `<PROJECT>: Update frontend dependencies for security updates (<packages>)`
- **Description:** Structured Jira Wiki Markup including:
  - Summary of the update
  - CVE & GHSA vulnerability IDs addressed
  - Table of packages updated (`from` → `to`)
  - List of superseded Bitbucket Renovate PRs

### Step 3.3: Set Fix Version & Start Progress
1. Query unreleased fix version for the project via `GET https://<JIRA_HOST>/rest/api/2/project/<KEY>/versions`.
2. Transition the ticket to `In Progress` (`transitionId: $JIRA_TRANSITION_START`; if unset, look it up with `jira_getTransitions`) providing `fixVersions: [{"id": "<version-id>"}]`.

### Step 3.4: Mandatory Commit Message Format
The commit message **must** start with the Jira ticket key:
```
<TICKET-KEY> chore(deps): update Angular to <version> and Nx to <version> for security updates
```

### Step 3.5: Close the Ticket on Completion
The **coding agent** closes its own ticket, so a ticket is only closed when the work actually succeeded. End every per-repo prompt file with an instruction like:

```
After committing and pushing successfully, transition <TICKET-KEY> to "Closed as Done"
(transitionId $JIRA_TRANSITION_DONE, or look it up via jira_getTransitions). If anything failed, leave it In Progress and report why.
```

---

## Workflow 4: Automated Sequential Orchestrator via Herdr

To prevent memory and CPU exhaustion from running multiple concurrent Angular/Nx builds, execute projects sequentially using Herdr.

### Architecture & Script Location
The reusable orchestrator daemon is provided by the `orchestrator` skill:
```bash
~/.config/opencode/skills/orchestrator/scripts/orchestrator.py
```

### Step 4.1: Queue Configuration
Define a queue JSON file (e.g. `/tmp/prompts/orchestrator_queue.json`):
```json
[
  {
    "name": "repo-a-deps",
    "workspace_label": "repo-a",
    "pane": "wN:p1",
    "cwd": "~/Projects/repo-a",
    "prompt_file": "/tmp/prompts/repo-a.md"
  },
  {
    "name": "repo-b-deps",
    "workspace_label": "repo-b",
    "pane": "wP:p1",
    "cwd": "~/Projects/repo-b",
    "prompt_file": "/tmp/prompts/repo-b.md"
  }
]
```

Tickets are **not** part of the queue: create and start them in Workflow 3 before queueing, and put the close instruction in each prompt file. `workspace_label` is the Herdr workspace to reuse/create (falls back to `name`). Only needed when `pane` is omitted.

### Step 4.2: Running the Orchestrator
Launch the orchestrator daemon in the background:
```bash
(ORCHESTRATOR_LOG=/tmp/prompts/orchestrator.log python3 ~/.config/opencode/skills/orchestrator/scripts/orchestrator.py /tmp/prompts/orchestrator_queue.json </dev/null >/dev/null 2>&1 &)
```

Monitor in real time:
```bash
tail -f /tmp/prompts/orchestrator.log
```

### Step 4.3: What the Orchestrator Automates
For each project in the queue:
1. **Workspace Setup:** Ensures a Herdr workspace exists for the repo and captures root pane.
2. **Agent Launch:** Starts `opencode` in that pane, naming the agent `<name>`.
3. **TUI Mount Wait:** Waits until OpenCode's input box (`Ask anything`) is rendered, since Herdr reports the agent ready before it accepts input.
4. **Prompt Dispatch & Verification:** Dispatches the prompt and verifies that the agent transitions into `working`. Accepts `working` status or the on-screen `esc interrupt` marker (~30s window); only resends when the input box is visibly empty, to avoid double submits.
5. **Completion Gate:** Waits until the agent completes all builds, tests, commits, and PR declines.
6. **Advance:** Pauses briefly to allow system cooldown, then starts the next project in the queue.

---

## Workflow 5: Obsolete Renovate PR Decline & Branch Cleanup

After consolidating dependencies and pushing to `blessed`, decline the superseded Renovate PRs and delete their remote branches.

### Mandatory Safety Protocol
1. **Confirm PRs to Decline:** Display PR IDs, titles, versions, and source branches. Confirm with user.
2. **Decline via REST API:**
   ```bash
   source ~/.profile-opencode 2>/dev/null; curl -sk \
     -H "Authorization: Bearer $BITBUCKET_API_TOKEN" \
     -H "Content-Type: application/json" \
     -X POST \
     "https://${BITBUCKET_HOST}/rest/api/1.0/projects/<KEY>/repos/<slug>/pull-requests/<ID>/decline?version=<VERSION>"
   ```
3. **Delete Remote Branches (Separately Confirmed):**
   ```bash
   git push origin --delete <branch-name>
   ```

---

## Quick Reference Summary

```
Filter PRs:      Only include PRs changing package.json / package-lock.json; skip pom.xml / gradle
Alignment:       Core @angular/* + CDK + Material + CLI share exact same version; align Nx together
Projects Map:    $PROJECTS_MAP
Jira Ticket:     Technical Improvement (11800), fixVersions on $JIRA_TRANSITION_START; agent closes via $JIRA_TRANSITION_DONE
Commit Format:   <TICKET-KEY> chore(deps): <summary>
Orchestration:   Sequential via ~/.config/opencode/skills/orchestrator/scripts/orchestrator.py
Herdr Prompts:   Wait for input box before prompting; verify working state; only resend if input box is empty
```
