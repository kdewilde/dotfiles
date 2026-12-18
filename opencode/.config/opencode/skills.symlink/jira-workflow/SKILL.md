---
name: jira-workflow
description: Manage JIRA tickets end-to-end -- create, branch, assign, transition, sprint, and fix version management with team conventions and API workarounds
license: Apache-2.0
compatibility: opencode
metadata:
  category: jira-workflow
  tools: jira, bitbucket, git
  languages: any
---

## What I Do

I manage the full lifecycle of JIRA tickets for the team. This includes creating tickets, creating correctly named git branches, assigning tickets, transitioning through workflow states, setting fix versions, and adding tickets to sprints. I encode team conventions and document workarounds for gaps in the JIRA MCP tools.

The team works across multiple projects; the list lives in the project map (`$PROJECTS_MAP`, see **Known Projects**).

## When to Use Me

Use me when:

- **Creating a JIRA ticket** -- The user wants to create a new Story, Bug, or Technical Improvement
- **Creating a branch for a JIRA ticket** -- The user mentions a JIRA ticket key and wants to start working on it
- **Transitioning a ticket** -- Moving a ticket between states (e.g., Open -> In Progress -> In Review)
- **Assigning a ticket** -- Assigning a ticket to a user
- **Managing sprints** -- Adding a ticket to the active sprint
- **Setting fix versions** -- Setting or discovering the current fix version
- **Any combination of the above** -- These steps are often done together in sequence

## Prerequisites

### Environment Variables

| Variable           | Required | Description                              |
| ------------------ | -------- | ---------------------------------------- |
| `JIRA_API_TOKEN`   | Yes      | Bearer token for JIRA REST API access    |
| `JIRA_HOST`        | Yes      | JIRA server hostname (used by MCP)       |
| `JIRA_USER`        | No       | Your JIRA username (default assignee)    |
| `PROJECTS_MAP`     | No       | Path to the project map (JSONC)          |

### Git Remote

The current working directory must be a git repository with an `origin` remote pointing to Bitbucket (needed for branch creation).

---

## Reference: Issue Types

| Issue Type            | ID    | Branch Prefix |
| --------------------- | ----- | ------------- |
| Bug                   | 1     | `bugfix/`     |
| Story                 | 44    | `feature/`    |
| Technical Improvement | 11800 | `feature/`    |

**Note:** Epic (43), Improvement (4), Initiative (11900), and Sub-task (5) also exist but are rarely created via this workflow.

---

## Reference: Workflow States

### All Statuses

| Status               | ID    | Category    |
| -------------------- | ----- | ----------- |
| Open                 | 1     | To Do       |
| In Progress          | 3     | In Progress |
| In Review            | 10233 | In Progress |
| To Correct           | 10031 | In Progress |
| Feedback Provided    | 12533 | In Progress |
| On Hold              | 10004 | In Progress |
| Waiting for feedback | 10003 | In Progress |
| Ready To Test        | 10034 | In Progress |
| Testing              | 10008 | In Progress |
| Closed               | 6     | Done        |

### Board Columns

All team boards share identical columns:

| Column                          | JIRA Status(es)                          |
| ------------------------------- | ---------------------------------------- |
| Seedlings & Pruning (To Do)     | Open, Feedback Provided, To Correct      |
| Dormant (On Hold)               | On Hold, Waiting for feedback             |
| Sprouting (In Progress)         | In Progress                              |
| Screening (Review)              | In Review                                |
| Ready To Phenotype              | Ready To Test                            |
| Phenotyping                     | Testing                                  |
| In Bloom (Done)                 | Closed                                   |

### Transition Map

Each status below lists its available transitions. Use `jira_getTransitions` to get the exact transition IDs for a specific ticket, as IDs can vary between projects.

**IMPORTANT:** Transition IDs are not stable across projects. Different projects use different IDs for the same logical transition. Always call `jira_getTransitions` on the actual ticket to get the correct ID.

#### From Open

| Transition Name       | Target Status        | Notes                          |
| --------------------- | -------------------- | ------------------------------ |
| To Progress           | In Progress          | **Requires `fixVersions`**     |
| On Hold               | On Hold              |                                |
| Waiting for Feedback  | Waiting for feedback |                                |
| Closed as Done        | Closed               |                                |
| Closed as Obsolete    | Closed               |                                |

#### From In Progress

| Transition Name       | Target Status        | Notes                          |
| --------------------- | -------------------- | ------------------------------ |
| To Review             | In Review            |                                |
| Dev Testing           | Testing              |                                |
| To be Corrected       | To Correct           |                                |
| Back to Open          | Open                 |                                |
| On Hold               | On Hold              |                                |
| Waiting for Feedback  | Waiting for feedback |                                |
| Closed as Done        | Closed               |                                |
| Closed as Obsolete    | Closed               |                                |

#### From In Review

| Transition Name       | Target Status        | Notes                          |
| --------------------- | -------------------- | ------------------------------ |
| To Progress           | In Progress          |                                |
| Ready for Test        | Ready To Test        |                                |
| On Hold               | On Hold              |                                |
| Waiting for Feedback  | Waiting for feedback |                                |
| Closed as Done        | Closed               |                                |
| Closed as Obsolete    | Closed               |                                |

#### From Testing

| Transition Name          | Target Status        | Notes                          |
| ------------------------ | -------------------- | ------------------------------ |
| Stop Dev Testing         | In Progress          |                                |
| To be Corrected          | To Correct           |                                |
| Back to ready to Test    | Ready To Test        |                                |
| On Hold                  | On Hold              |                                |
| Waiting for Feedback     | Waiting for feedback |                                |
| Closed as Done           | Closed               |                                |
| Closed as Obsolete       | Closed               |                                |

#### From Ready To Test

| Transition Name       | Target Status        | Notes                          |
| --------------------- | -------------------- | ------------------------------ |
| Start Testing         | Testing              |                                |
| On Hold               | On Hold              |                                |
| Waiting for Feedback  | Waiting for feedback |                                |
| Closed as Done        | Closed               |                                |
| Closed as Obsolete    | Closed               |                                |

#### From On Hold / Waiting for feedback / Feedback Provided / To Correct

These statuses are "hub" states that can transition to most other statuses:

- Open, In Progress, In Review, To Correct, Ready To Test, Testing
- On Hold, Waiting for Feedback
- Closed as Done, Closed as Obsolete

#### From Closed

Closed tickets can be reopened to most statuses:

- Open, In Progress, In Review, To Correct, Ready To Test, Testing
- On Hold, Waiting for Feedback

---

## Workflow: Create a Ticket

### Step 1: Determine Issue Type

Map the user's description to an issue type:

| User says                                    | Issue Type            | ID    |
| -------------------------------------------- | --------------------- | ----- |
| "bug", "broken", "fix"                       | Bug                   | 1     |
| "story", "feature", "user story"             | Story                 | 44    |
| "tech debt", "upgrade", "dependency update"  | Technical Improvement | 11800 |

### Step 2: Determine Project Key

Use the project key from the JIRA ticket context or infer from the current git repository. See the **Known Projects** table below to map between repository names and JIRA project keys. If unknown, ask the user.

### Step 3: Determine Labels

Common labels and their meaning:

| Label    | Meaning                                    |
| -------- | ------------------------------------------ |
| `PP`     | Standard team label (Plant Pathology/Team) |
| `Hotfix` | Urgent production fix                      |
| `RC-fix` | Fix targeting the release candidate        |

### Step 4: Create the Issue

```
jira_createIssue(
  projectId: "<PROJECT_KEY>",
  summary: "<title>",
  description: "<JIRA Wiki Markup description>",
  issueTypeId: "<type_id>",
  customFields: { "labels": ["PP"] }
)
```

---

## Workflow: Create a Branch

### Branch Naming Convention

```
<prefix>/<TICKET-KEY>-<kebab-case-summary>
```

### Rules for the Summary Part

1. **Lowercase** the entire summary
2. **Replace** spaces and special characters with hyphens (`-`)
3. **Remove** any characters that are not alphanumeric or hyphens
4. **Collapse** consecutive hyphens into a single hyphen
5. **Trim** leading/trailing hyphens
6. **Truncate** the summary portion to a maximum of **60 characters** (cut at the last full word before the limit)
7. The ticket key (e.g., `PROJ-12245`) is NOT counted toward the 60-character limit

### Branch Prefix Rules

| JIRA Issue Type       | Branch Prefix |
| --------------------- | ------------- |
| Bug                   | `bugfix/`     |
| Story                 | `feature/`    |
| Technical Improvement | `feature/`    |
| Improvement           | `feature/`    |
| *(any other type)*    | `feature/`    |

**Hotfix override:** If the ticket has the `Hotfix` label, use `hotfix/` regardless of issue type.

### Base Branch Rules

| JIRA Label   | Base Branch | Description                          |
| ------------ | ----------- | ------------------------------------ |
| `Hotfix`     | `master`    | Urgent production fixes              |
| `RC-fix`     | `RC`        | Fixes targeting the release candidate |
| *(default)*  | `blessed`   | Normal development work              |

**Priority:** If a ticket has both `Hotfix` and `RC-fix` labels, `Hotfix` takes precedence (branch from `master`).

### Step 1: Fetch the JIRA Ticket

```
jira_getIssue(issueKey: "<TICKET-KEY>", fields: ["summary", "issuetype", "labels"])
```

### Step 2: Determine Prefix, Base Branch, and Branch Name

Apply the prefix rules, base branch rules, and naming convention above.

### Step 3: Create the Branch

```bash
git fetch origin
git checkout -b <branch-name> origin/<base-branch>
```

### Step 4: Confirm

Display the branch name, base branch, ticket key and summary. Remind the user to push when ready: `git push -u origin <branch-name>`.

**IMPORTANT:** Do NOT push the branch to the remote unless the user explicitly asks.

### Examples

```
Ticket:  PROJ-12245
Summary: "Update frontend dependencies with security vulnerabilities"
Type:    Technical Improvement
Labels:  [PP]

Branch:  feature/PROJ-12245-update-frontend-dependencies-with-security
Base:    blessed
```

```
Ticket:  PROJ-11534
Summary: "Pagination filtering and loading in IQ is broken"
Type:    Bug
Labels:  []

Branch:  bugfix/PROJ-11534-pagination-filtering-and-loading-in-iq-is-broken
Base:    blessed
```

```
Ticket:  PROJ-12200
Summary: "Update all Atlassian URLs due to migration"
Type:    Bug
Labels:  [Hotfix]

Branch:  hotfix/PROJ-12200-update-all-atlassian-urls-due-to-migration
Base:    master
```

---

## Workflow: Assign a Ticket

### Step 1: Resolve the Username

JIRA usernames may differ from Bitbucket slugs (e.g., Bitbucket `$BITBUCKET_USER` vs JIRA `$JIRA_USER`). Use the Bitbucket MCP to resolve:

```
bitbucket_getUser(filter: "<name or email>")
```

The `name` field from the Bitbucket response is typically the JIRA username.

### Step 2: Assign

```
jira_updateIssue(issueKey: "<TICKET-KEY>", customFields: { "assignee": { "name": "<username>" } })
```

---

## Workflow: Transition a Ticket

### Step 1: Get Available Transitions

Always call `jira_getTransitions` first to get the exact transition IDs for the specific ticket:

```
jira_getTransitions(issueKey: "<TICKET-KEY>")
```

### Step 2: Find the Matching Transition

Match the desired target status name against the `to.name` field in the transitions response. Use the corresponding transition `id`.

### Step 3: Handle Required Fields

**The Open -> In Progress transition requires `fixVersions`.** If the transition fails with a field validation error, check the error details for required fields.

To discover the current fix version, query recent tickets in the same project:

```
jira_searchIssues(
  jql: "project = <PROJECT> AND fixVersion is not EMPTY ORDER BY updated DESC",
  fields: ["fixVersions"],
  maxResults: 5
)
```

Use the most common unreleased fix version from the results.

### Step 4: Execute the Transition

```
jira_transitionIssue(
  issueKey: "<TICKET-KEY>",
  transitionId: "<id>",
  fields: { "fixVersions": [{ "id": "<version_id>" }] }  // only if required
)
```

### Multi-Step Transitions

To move a ticket through multiple states (e.g., Open -> In Progress -> In Review), execute each transition sequentially. You must call `jira_getTransitions` after each transition to get the new available transitions.

**Example: Open -> In Review**

1. Get transitions from Open -> find "To Progress" -> transition (with fixVersions)
2. Get transitions from In Progress -> find "To Review" -> transition

---

## Workflow: Set Fix Version

The fix version is required when transitioning to **In Progress** and should be set on all active tickets.

### Step 1: Discover the Current Fix Version

```
jira_searchIssues(
  jql: "project = <PROJECT> AND fixVersion is not EMPTY ORDER BY updated DESC",
  fields: ["fixVersions"],
  maxResults: 5
)
```

Look for the most common unreleased version (where `released: false`).

### Step 2: Set via Transition or Update

- **During transition:** Pass as a field in `jira_transitionIssue`
- **Standalone update:** Use `jira_updateIssue(issueKey, customFields: { "fixVersions": [{ "id": "<id>" }] })`

---

## Workflow: Add to Sprint

**IMPORTANT: The JIRA MCP `jira_updateIssue` tool CANNOT set the sprint field.** The sprint custom field (`customfield_10004`) is not on the edit screen. You must use the Agile REST API directly via `curl`.

### Step 1: Find the Active Sprint

Query a ticket that is already in an active sprint:

```
jira_searchIssues(
  jql: "project = <PROJECT> AND sprint in openSprints() ORDER BY updated DESC",
  fields: ["sprint"],
  maxResults: 1
)
```

Then get the sprint details:

```
jira_getIssue(issueKey: "<ticket from above>", fields: ["sprint"])
```

The sprint object contains `id` and `name` (e.g., `{ "id": 12345, "name": "Team 145" }`).

### Step 2: Add the Ticket to the Sprint

Use `curl` with the Agile REST API:

```bash
curl -s -X POST "https://<JIRA_HOST>/rest/agile/1.0/sprint/<sprint_id>/issue" \
  -H "Authorization: Bearer $JIRA_API_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"issues": ["<TICKET-KEY>"]}'
```

### Step 3: Verify

```
jira_getIssue(issueKey: "<TICKET-KEY>", fields: ["sprint"])
```

Confirm the sprint field shows the expected sprint name and ID.

---

## Workflow: Full Ticket Lifecycle (Example)

When the user asks to create a ticket, branch, and move it through the workflow, execute these steps in order:

1. **Create the ticket** (see Create a Ticket workflow)
2. **Create the branch** (see Create a Branch workflow)
3. **Assign the ticket** (see Assign a Ticket workflow)
4. **Transition to In Progress** (requires fix version -- see Transition workflow)
5. **Add to sprint** (see Add to Sprint workflow)
6. *(user does work, pushes, creates PR)*
7. **Transition to In Review** (see Transition workflow)

---

## Known Projects

The project map is a local-only JSONC file at `$PROJECTS_MAP` (git-ignored). It is the **single source of truth** for Jira key ↔ Bitbucket project/repo, local checkout dir, default branch and frontend path. Read it whenever you need to map a repository to a Jira key or vice versa (it has `//` comments, strip them before parsing as JSON).

- Entries may have `aliases` (alternative Jira keys that resolve to the same project).
- `localDir` is set when the local checkout dir under `~/Projects` differs from `repoSlug`.
- If `$PROJECTS_MAP` is unset or the file is missing, infer from the git remote and ask the user to confirm.
- Template: `~/.config/opencode/skills/shared/projects.example.jsonc`.

---

## Quick Reference

```
Issue Types:   Bug (1), Story (44), Technical Improvement (11800)

Branch:        <prefix>/<TICKET-KEY>-<kebab-case-summary>
  Prefixes:    Bug -> bugfix/, Hotfix label -> hotfix/, else -> feature/
  Base:        Hotfix -> master, RC-fix -> RC, default -> blessed
  Max summary: 60 chars (truncate at last full word)

Transitions:   Always use jira_getTransitions to get IDs (they vary per project)
  Open -> In Progress:     requires fixVersions field
  In Progress -> In Review: no extra fields

Sprint:        curl POST /rest/agile/1.0/sprint/{id}/issue (MCP can't set sprint field)
Fix Version:   Query recent tickets to discover current version
Username:      Use bitbucket_getUser to resolve JIRA username from Bitbucket slug
```
