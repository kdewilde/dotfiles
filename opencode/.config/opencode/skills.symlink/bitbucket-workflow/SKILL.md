---
name: bitbucket-workflow
description: Manage Bitbucket PRs end-to-end -- decline PRs, delete remote branches, search code across repositories, and filter inbox PRs by front-end / directory criteria (e.g. ngclient, html, ts, scss, package.json) to remove reviewer assignment
license: Apache-2.0
compatibility: opencode
metadata:
  category: bitbucket-workflow
  tools: bitbucket, git
  languages: any
---

## What I Do

I manage Bitbucket pull request workflows that are not supported out of the box by the Bitbucket MCP tools. This includes listing PRs, declining PRs via the REST API, deleting remote source branches, searching code across all Bitbucket repositories, and filtering review inbox PRs by modified file paths (e.g., frontend-only changes in `ngclient/`) to unassign or remove yourself as reviewer from non-relevant PRs.

> **Note on Dependency & Renovate Updates:** For discovering frontend Renovate PRs, version alignment across Angular & Nx ecosystems, tracking via Jira tickets, and sequential Herdr orchestration, use the dedicated **`renovate-workflow`** skill (`skill(name: "renovate-workflow")`).

> **GitHub-hosted repos:** If `origin` points to `github.com`, use the **`github-workflow`** skill (`skill(name: "github-workflow")`) instead.

## When to Use Me

Use me when:

- **Filtering Inbox PRs by Front-End / Folder Changes** -- The user only reviews front-end code (e.g. `ngclient/`, `.html`, `.ts`, `.scss`, `package.json`, etc.) and wants to unassign / remove themselves (`$JIRA_USER`) as reviewer from non-FE or backend-only PRs
- **Listing Open PRs** -- The user wants to see open PRs in a project or inbox
- **Declining PRs** -- The user wants to decline one or more open PRs (Renovate or otherwise)
- **Cleaning up stale PRs** -- Removing old PRs and their branches
- **Deleting remote branches** -- After declining PRs, cleaning up leftover branches
- **Searching code across Bitbucket** -- Finding which projects/repos use a specific symbol, function, class, or string

## MANDATORY Safety Protocol

Declining PRs and deleting branches are **destructive operations**. They are treated as **two separate steps**, each requiring its own confirmation.

### Step A: Decline PRs

1. **Present the list** -- Show the user exactly which PRs will be declined. Include PR ID, title, source branch, and version number.
2. **Ask for confirmation** -- Do NOT proceed until the user explicitly confirms.
3. **Execute** -- Only after confirmation, decline the PRs.

### Step B: Delete Remote Branches

After declining, **always ask separately** whether the user also wants the remote source branches deleted:

> The following remote branches are left over from the declined PRs:
>
> - `renovate/npm-lodash-es-vulnerability`
> - `renovate/npm-angular-core-vulnerability`
>
> Would you also like me to delete these remote branches?

4. **Wait for confirmation** -- Only delete branches if the user explicitly says yes.
5. **Execute** -- Delete the branches via `git push origin --delete`.

**NEVER decline PRs or delete branches without explicit user confirmation. NEVER assume the user wants branches deleted -- always ask.**

## Prerequisites

### Environment Variables

The following environment variables **must** be set (typically in `~/.profile-opencode`):

| Variable              | Required | Description                                |
| --------------------- | -------- | ------------------------------------------ |
| `BITBUCKET_API_TOKEN` | Yes      | Bearer token for Bitbucket REST API access |
| `BITBUCKET_HOST`      | Yes      | Bitbucket server hostname (used by MCP)    |

### Git Remote

The current working directory must be a git repository with an `origin` remote pointing to Bitbucket. The skill extracts the project key and repository slug from the remote URL and uses it for branch deletion via `git push origin --delete`.

Supported remote URL formats:

```
ssh://git@bitbucket.example.com:7999/PROJECTKEY/repo-name.git
https://bitbucket.example.com/scm/PROJECTKEY/repo-name.git
```

### Bitbucket Host

The Bitbucket host URL is derived from the git remote URL. The skill parses the remote to construct the REST API base URL.

---

## Workflow: List Renovate PRs

### Step 1: Detect Project Key and Repository Slug

Parse the git remote URL to extract the Bitbucket project key and repository slug:

```bash
git remote get-url origin
```

Extract from the URL:

- **Project Key**: The path segment before the repo name (e.g., `PRJKEY` from `.../prjkey/my-repo.git`)
- **Repository Slug**: The repo name without `.git` (e.g., `my-repo`)

**Important:** The project key in the URL may be lowercase. Convert it to UPPERCASE for the API calls.

### Step 2: Fetch All Open PRs

Use the Bitbucket MCP tool `bitbucket_getPullRequests` to fetch all open PRs:

```
bitbucket_getPullRequests(
  projectKey: "<PROJECT_KEY>",
  repositorySlug: "<repo-slug>",
  state: "OPEN"
)
```

### Step 3: Filter for Renovate PRs

From the results, filter PRs where **any** of the following are true:

- The PR author's `displayName` contains "Access Token User" or "Renovate" or the author type is `SERVICE`
- The PR branch name starts with `renovate/`
- The PR description contains "This PR has been generated by [Renovate Bot]" or "renovatebot.com"

### Step 4: Present Results

Display the Renovate PRs in a clear table format:

```
Found <N> open Renovate PR(s) for <project>/<repo>:

| # | PR   | Title                                              | Branch                                    | Target  | Security |
|---|------|----------------------------------------------------|-------------------------------------------|---------|----------|
| 1 | #594 | Update dependency lodash-es to v4.18.1 [SECURITY]  | renovate/npm-lodash-es-vulnerability      | blessed | Yes      |
| 2 | #593 | Update dependency @angular/core to v20.3.18 [SEC.] | renovate/npm-angular-core-vulnerability   | blessed | Yes      |
```

Include for each PR:

- **PR ID** (with link if possible)
- **Title**
- **Source branch** (the `fromRef` display ID)
- **Target branch** (the `toRef` display ID)
- **Created date** (formatted as human-readable date)
- **Reviewer count** and any approvals
- **Security tags** -- highlight if the title contains `[SECURITY]`

### Step 5: Summary

After the table, provide a brief summary:

- Total number of open Renovate PRs
- How many are security-related (title contains `[SECURITY]`)
- The target branch(es) they're targeting
- Whether any have approvals

### Edge Cases

#### No Open Renovate PRs

If no Renovate PRs are found, tell the user:

> No open Renovate PRs found for <project>/<repo>. The repository is up to date with dependency updates, or Renovate may not be configured for this repository.

#### Many Open PRs (Non-Renovate)

If there are many open PRs but none from Renovate, inform the user:

> Found <N> open PRs for <project>/<repo>, but none are from Renovate Bot.

#### Cannot Determine Remote

If the git remote cannot be parsed, ask the user to provide the project key and repository slug manually.

---

## Workflow: Consolidate Renovate Dependency Updates

> **Dedicated Skill:** Renovate dependency discovery, Angular & Nx version alignment, Jira tracking, and sequential Herdr orchestration have moved to the dedicated **`renovate-workflow`** skill (`skill(name: "renovate-workflow")`). Refer to `renovate-workflow` for end-to-end dependency management.

---

---

## Workflow: Decline PRs

### Step 1: Identify PRs to Decline

Before declining, you need the following for each PR:

- **Project Key** (e.g., `PRJKEY`)
- **Repository Slug** (e.g., `my-repo`)
- **PR ID** (e.g., `594`)
- **PR Version** (required for optimistic locking -- get this from `bitbucket_getPullRequests` or `bitbucket_getPullRequest`)
- **Source Branch** (e.g., `renovate/npm-lodash-es-vulnerability`)

The PR version is **critical** -- the decline API call will fail without the correct version number.

### Step 2: Present Plan and Ask for Confirmation to Decline

Show the user exactly which PRs will be declined:

```
I will decline the following PRs:

| PR   | Title                                              | Branch                                  | Version |
|------|----------------------------------------------------|-----------------------------------------|---------|
| #594 | Update dependency lodash-es to v4.18.1 [SECURITY]  | renovate/npm-lodash-es-vulnerability    | 1       |
| #593 | Update dependency @angular/core to v20.3.18 [SEC.] | renovate/npm-angular-core-vulnerability | 1       |

Shall I proceed with declining these PRs?
```

**Important:** At this stage, only ask about declining. Branch deletion is a separate follow-up question.

### Step 3: Decline PRs via Bitbucket REST API

Use `curl` with the Bearer token to decline each PR. The API endpoint is:

```
POST /rest/api/1.0/projects/{projectKey}/repos/{repositorySlug}/pull-requests/{prId}/decline?version={version}
```

**Command template:**

```bash
source ~/.profile-opencode 2>/dev/null; curl -sk \
  -H "Authorization: Bearer $BITBUCKET_API_TOKEN" \
  -H "Content-Type: application/json" \
  -X POST \
  "https://<bitbucket-host>/rest/api/1.0/projects/<PROJECT_KEY>/repos/<repo-slug>/pull-requests/<PR_ID>/decline?version=<VERSION>"
```

**Determining the Bitbucket host from the git remote:**

```bash
# From SSH remote: ssh://git@bitbucket.example.com:7999/PROJECT/repo.git
# Host is: bitbucket.example.com

# From HTTPS remote: https://bitbucket.example.com/scm/PROJECT/repo.git
# Host is: bitbucket.example.com
```

**Example with real values:**

```bash
source ~/.profile-opencode 2>/dev/null; curl -sk \
  -H "Authorization: Bearer $BITBUCKET_API_TOKEN" \
  -H "Content-Type: application/json" \
  -X POST \
  "https://$BITBUCKET_HOST/rest/api/1.0/projects/PRJKEY/repos/my-repo/pull-requests/594/decline?version=1"
```

**Verifying success:** Parse the JSON response and check that `state` equals `"DECLINED"`:

```bash
source ~/.profile-opencode 2>/dev/null; curl -sk \
  -H "Authorization: Bearer $BITBUCKET_API_TOKEN" \
  -H "Content-Type: application/json" \
  -X POST \
  "https://$BITBUCKET_HOST/rest/api/1.0/projects/PRJKEY/repos/my-repo/pull-requests/594/decline?version=1" \
  2>&1 | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('state', 'UNKNOWN'), '-', d.get('title', 'no title'))"
```

Expected output: `DECLINED - Update dependency lodash-es to v4.18.1 [SECURITY]`

**Parallel execution:** When declining multiple PRs, run the curl commands **in parallel** (multiple Bash tool calls in a single message) for efficiency, since they are independent operations.

### Step 4: Ask Permission to Delete Remote Branches

After successfully declining the PRs, **ask the user separately** whether they also want the remote source branches deleted:

```
The PRs have been declined. The following remote branches are still present:

- renovate/npm-lodash-es-vulnerability
- renovate/npm-angular-core-vulnerability

Would you also like me to delete these remote branches?
```

**Only proceed with branch deletion if the user explicitly confirms.**

### Step 5: Delete Remote Branches (If Confirmed)

If the user confirms, delete the remote source branches using git:

```bash
git push origin --delete <branch-name>
```

**Example:**

```bash
git push origin --delete renovate/npm-lodash-es-vulnerability
```

**Parallel execution:** When deleting multiple branches, run the git commands **in parallel** for efficiency.

### Step 6: Report Results

Present a summary table showing the result of each operation:

```
| PR   | Title                                             | Declined | Branch Deleted |
|------|---------------------------------------------------|----------|----------------|
| #594 | Update dependency lodash-es to v4.18.1 [SECURITY] | Yes      | Yes            |
| #593 | Update dependency @angular/core to v20.3.18 [SEC] | Yes      | Yes            |
| #592 | Update dependency @angular/compiler [SECURITY]    | Yes      | No (kept)      |

All 3 PRs declined. 2 branches removed, 1 kept.
```

If the user chose not to delete branches, the "Branch Deleted" column should show "No (kept)" for all rows.

---

## Error Handling

### Version Mismatch

If the decline call returns an error about version mismatch, the PR may have been updated since you last fetched it. Re-fetch the PR details to get the current version:

```
bitbucket_getPullRequest(projectKey, repositorySlug, pullRequestId)
```

Then retry with the updated version number.

### PR Already Declined/Merged

If the PR is already in a non-OPEN state, the decline call will fail. Skip it and inform the user:

> PR #594 is already DECLINED/MERGED -- skipping.

### Branch Already Deleted

If `git push origin --delete` fails because the branch doesn't exist, it's already been cleaned up. Inform the user and continue with the remaining branches.

### Authentication Failure

If the curl command returns a 401 error, the `BITBUCKET_API_TOKEN` may be expired or invalid. Tell the user to verify their token in `~/.profile-opencode`.

---

## Common Workflows

### Decline All Open Renovate PRs

This is the most common use case -- combining the List and Decline workflows:

1. **List Renovate PRs** (see List Renovate PRs workflow above)
2. **Present the list** to the user with PR IDs, titles, branches, and versions
3. **Ask for confirmation** to decline all of them
4. **Decline all PRs** in parallel via the REST API
5. **Ask separately** if the user also wants the remote branches deleted
6. **If confirmed**, delete all remote branches in parallel via git
7. **Report results**

### Decline a Single PR

1. **Get PR details** using `bitbucket_getPullRequest` (need the version number)
2. **Confirm with user** to decline
3. **Decline** via REST API
4. **Ask** if the user also wants the branch deleted
5. **If confirmed**, delete branch via git
6. **Report result**

### Decline PRs Without Deleting Branches

If the user says no to branch deletion, skip the git delete step and only execute the decline API calls. The branches remain on the remote for future reference.

---

## Convention: PR Title Must Include JIRA Ticket Key

When creating a pull request, the PR title **must** start with the JIRA ticket key so that Bitbucket auto-links it to the JIRA ticket.

**Format:**

```
<TICKET-KEY> <commit message or description>
```

**Examples:**

```
PROJ-44 feat(theme): add anchor color examples and refactor theme demo page
PROJ-45 fix: resolve pagination issue in list view
PROJ-107 chore: update dependencies
```

**Rules:**

- The ticket key goes **before** the conventional commit prefix (e.g., `feat:`, `fix:`)
- If the branch name contains a ticket key (e.g., `feature/PROJ-44-some-description`), extract it from there
- This makes the ticket key clickable in the Bitbucket PR UI, linking directly to the JIRA ticket

---

## Quick Reference

```
List Renovate:  bitbucket_getPullRequests + filter by renovate/ branch or SERVICE author
Decline API:    POST /rest/api/1.0/projects/{key}/repos/{slug}/pull-requests/{id}/decline?version={ver}
Auth:           Authorization: Bearer $BITBUCKET_API_TOKEN
Branch delete:  git push origin --delete <branch-name>
Version:        Required -- get from getPullRequests or getPullRequest response
Parallel:       Decline calls and branch deletes can run in parallel
Safety:         ALWAYS confirm with user before declining or deleting
Remote parse:   git remote get-url origin -> extract project key (UPPERCASE) + repo slug
```

---

## Workflow: Search Code Across Bitbucket

Search for a symbol, function name, class, or any string across all repositories on the Bitbucket server. This is useful for auditing usage of library exports before deprecating or removing them.

### Authentication

Code search uses a **Basic auth** credential that is separate from the Bearer token used for PR operations. The credentials are hardcoded as a Base64-encoded string for a read-only service account:

```
Authorization: Basic Qml0YnVja2V0X1JlYWQ6RHh3cm1ZeGRINURMUDJWcDd2elI=
```

This decodes to `Bitbucket_Read:DxwrmYxdH5DLP2Vp7vzR`.

### API Endpoint

The Bitbucket Server code search API uses a **POST** request:

```
POST https://$BITBUCKET_HOST/rest/search/latest/search
Content-Type: application/json
Accept: application/json
```

### Request Body

```json
{
  "query": "<SEARCH_TERM>",
  "entities": {
    "code": {
      "start": 0,
      "limit": 25
    }
  }
}
```

- `query` -- The search term (function name, class name, variable, string, etc.)
- `entities.code.start` -- Pagination offset (0-based)
- `entities.code.limit` -- Number of results per page (max 25)

### Command Template

```bash
curl -s --max-time 15 -X POST \
  -H "Authorization: Basic Qml0YnVja2V0X1JlYWQ6RHh3cm1ZeGRINURMUDJWcDd2elI=" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json" \
  "https://$BITBUCKET_HOST/rest/search/latest/search" \
  -d '{"query":"<SEARCH_TERM>","entities":{"code":{"start":0,"limit":25}}}' \
  | python3 -c "
import sys,json
d=json.load(sys.stdin)
if 'code' in d:
  print(f'count: {d[\"code\"].get(\"count\",0)}')
  for v in d['code'].get('values',[]):
    r=v.get('repository',{})
    f=v.get('file','?')
    print(f'  {r.get(\"project\",{}).get(\"key\",\"?\")}/{r.get(\"slug\",\"?\")}: {f}')
else:
  print(json.dumps(d,indent=2)[:500])
"
```

### Parsing Results

The response JSON has this structure:

```json
{
  "scope": { "type": "GLOBAL" },
  "code": {
    "count": 4,
    "isLastPage": true,
    "start": 0,
    "values": [
      {
        "repository": {
          "slug": "repo-a",
          "project": { "key": "PRJA" }
        },
        "file": "ngclient/libs/.../some-component.ts"
      }
    ]
  }
}
```

Key fields:
- `code.count` -- Total number of matches
- `code.values[].repository.project.key` -- Bitbucket project key
- `code.values[].repository.slug` -- Repository slug
- `code.values[].file` -- File path within the repository
- `code.isLastPage` -- Whether there are more results to paginate

### Pagination

If `code.isLastPage` is `false`, increment `start` by `limit` to fetch the next page:

```json
{
  "query": "<SEARCH_TERM>",
  "entities": {
    "code": {
      "start": 25,
      "limit": 25
    }
  }
}
```

### Presenting Results

Present the results grouped by project/repo with a count:

```
Found <N> results for "<SEARCH_TERM>":

| Project | Repo | # Hits |
|---------|------|--------|
| PRJA    | repo-a | 6    |
| PRJB    | repo-c | 2    |

Files:
  PRJA/repo-a: ngclient/libs/.../component-a.ts
  PRJA/repo-a: ngclient/libs/.../component-b.ts
  PRJB/repo-c:   ngclient/libs/.../component-c.ts
```

### Edge Cases

#### Zero Results

If `code.count` is 0, report clearly:

> No results found for "<SEARCH_TERM>" across Bitbucket. This symbol is not used in any project.

#### Known Limitation: Incomplete Index

The Bitbucket code search index may occasionally be incomplete or stale. If you get 0 results but suspect the term should exist, note this to the user:

> The Bitbucket code search API returned 0 results. Note that the search index may not cover all repositories or branches. Consider verifying via the Bitbucket UI search at:
> `https://$BITBUCKET_HOST/plugins/servlet/search?q=<SEARCH_TERM>`

### Common Use Cases

- **Deprecation audit** -- Check if a symbol is used before deprecating it (e.g., `CANCEL_ROW_COLUMN_DEFINITION`)
- **Migration planning** -- Find all consumers of an API before making breaking changes
- **Dependency analysis** -- See which projects import a specific library export
- **Code duplication** -- Find copies of utility functions across repos

---

## Workflow: Filter Inbox PRs and Remove Reviewer (Non-Front-End / Folder Filter)

When a developer is responsible for reviewing changes in specific domains (e.g., front-end code, `ngclient/`), they often get assigned to backend-only PRs or PRs that do not touch their domain. This workflow finds all PRs awaiting the user's review (`$JIRA_USER`), checks all changed files against front-end criteria, and removes the user as a reviewer from PRs that do not touch front-end code.

### Front-End File Matching Rules

A file path is considered **Front-End (FE)** if **any** of the following match:
1. Located inside a frontend folder: starts with or contains `ngclient/` (e.g. `ngclient/apps/...`, `ngclient/libs/...`)
2. Standard web/FE extensions: `.html`, `.ts`, `.tsx`, `.js`, `.mjs`, `.cjs`, `.scss`, `.css`, `.less`
3. Node / JS / FE package and build config files (any folder):
   - `package.json`, `package-lock.json`, `yarn.lock`, `pnpm-lock.yaml`, `.npmrc`
   - `angular.json`, `nx.json`, `project.json`, `tsconfig*.json`
   - `playwright.config.ts`, `jest.config.*`, `karma.conf.js`

If a PR contains **zero** files matching the above rules (e.g., only Java, Groovy, Kotlin, SQL, Gradle, Bamboo/GitLab YAML, or documentation files outside `ngclient/`), it is classified as **NO-FE** and is a candidate for reviewer removal.

### Step 1: Fetch Review Inbox

Use the Bitbucket MCP tool `bitbucket_getInboxPullRequests`:

```
bitbucket_getInboxPullRequests(limit: 100)
```

The response structure contains:
```json
{
  "success": true,
  "data": {
    "pullRequests": [
      {
        "id": 9336,
        "title": "...",
        "repository": {
          "slug": "repo-a",
          "projectKey": "PRJA"
        },
        "reviewers": [...]
      }
    ]
  }
}
```

### Step 2: Inspect Changed Files for Each PR

Because some PRs touch hundreds of files, fetch changes using the Bitbucket REST API endpoint with `limit=1000` (or `bitbucket_getPullRequestChanges` with a high limit):

```bash
source ~/.profile-opencode 2>/dev/null; curl -sk \
  -H "Authorization: Bearer $BITBUCKET_API_TOKEN" \
  "https://<bitbucket-host>/rest/api/1.0/projects/<PROJECT_KEY>/repos/<REPO_SLUG>/pull-requests/<PR_ID>/changes?limit=1000"
```

**Fast Batch Classification Script:**

```python
import re

FE_EXTENSIONS = re.compile(r'\.(html|ts|tsx|js|mjs|cjs|scss|css|less)$', re.IGNORECASE)
FE_CONFIGS = re.compile(r'(^|/)(package(-lock)?\.json|yarn\.lock|pnpm-lock\.yaml|angular\.json|nx\.json|project\.json|tsconfig[^/]*\.json|\.npmrc|playwright\.config\.ts)$', re.IGNORECASE)

def is_fe_path(path: str) -> bool:
    if "ngclient/" in path:
        return True
    if FE_EXTENSIONS.search(path):
        return True
    if FE_CONFIGS.search(path):
        return True
    return False

# If [p for p in changed_paths if is_fe_path(p)] is empty, candidate for removal!
```

### Step 3: Present Candidates and Ask for Confirmation

**CRITICAL:** Never remove reviewers without showing the list and getting explicit confirmation from the user.

Display a structured table of PRs without changes in front-end code:

```
Found <N> PRs awaiting your review that do NOT touch front-end code:

| Repository | PR # | Title | Changed Files Summary |
|------------|------|-------|-----------------------|
| PRJA/repo-a  | #9336| PROJ-12431 | 3 Java/Groovy files |
| PRJA/repo-a  | #9327| Feature/PROJ-12391 RC | 350 files (Java, Gradle, docs) |
| PRJA/repo-b  | #2940| PROJ-2808  | 14 Java, YAML files |
| PRJA/repo-b  | #2941| PROJ-2808  | 1 Bamboo YAML file |
| PRJB/repo-c    | #1003| PROJ-845     | 2 Java files |

Would you like me to remove you as a reviewer from these PRs?
```

### Step 4: Remove Reviewer via Bitbucket API

Once confirmed by the user, for each PR:

1. Fetch full PR details using `bitbucket_getPullRequest` to obtain the latest `version` (for optimistic locking) and the current `reviewers` list:
   ```
   bitbucket_getPullRequest(
     projectKey: "<PROJECT_KEY>",
     repositorySlug: "<repo-slug>",
     pullRequestId: "<PR_ID>"
   )
   ```
2. Filter the `reviewers` array to exclude the user (`name` == `$JIRA_USER` or current user):
   ```python
   updated_reviewers = [r["user"]["name"] for r in pr_data["reviewers"] if r["user"]["name"] != os.environ["JIRA_USER"]]
   ```
3. Update the PR with the filtered reviewers list:
   ```
   bitbucket_updatePullRequest(
     projectKey: "<PROJECT_KEY>",
     repositorySlug: "<repo-slug>",
     pullRequestId: "<PR_ID>",
     version: <current_version>,
     reviewers: updated_reviewers
   )
   ```

### Step 5: Report Results

Output a summary of the updated PRs confirming removal.

---

## Quick Reference

```
List Renovate:   bitbucket_getPullRequests + filter by renovate/ branch or SERVICE author
Decline API:     POST /rest/api/1.0/projects/{key}/repos/{slug}/pull-requests/{id}/decline?version={ver}
Auth (PRs):      Authorization: Bearer $BITBUCKET_API_TOKEN
Auth (Search):   Authorization: Basic Qml0YnVja2V0X1JlYWQ6RHh3cm1ZeGRINURMUDJWcDd2elI=
Branch delete:   git push origin --delete <branch-name>
Code search:     POST /rest/search/latest/search  {"query":"...","entities":{"code":{"start":0,"limit":25}}}
Inbox PRs:       bitbucket_getInboxPullRequests
PR Changes:      bitbucket_getPullRequestChanges(projectKey, repositorySlug, pullRequestId)
Update Reviewer: bitbucket_updatePullRequest(projectKey, repositorySlug, pullRequestId, version, reviewers=[...])
Version:         Required for updates/declines -- get from getPullRequest response
Parallel:        Decline calls, change lookups, and branch deletes can run in parallel
Safety:          ALWAYS confirm with user before declining PRs, deleting branches, or removing reviewers
Remote parse:    git remote get-url origin -> extract project key (UPPERCASE) + repo slug
```
