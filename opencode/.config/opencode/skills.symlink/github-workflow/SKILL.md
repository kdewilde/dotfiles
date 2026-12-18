---
name: github-workflow
description: Manage GitHub PRs end-to-end via the `gh` CLI -- find the PR for a ticket/branch, inspect status/checks/conflicts, list and reply to/resolve review threads, create/edit/review/merge/close PRs, delete remote branches, search code across the org, and filter review-requested PRs by front-end criteria
license: Apache-2.0
compatibility: opencode
metadata:
  category: github-workflow
  tools: gh, git
  languages: any
---

## What I Do

I manage GitHub pull request workflows using the `gh` CLI (no MCP server needed). This includes finding the PR for a Jira ticket or the current branch, summarising status (checks, mergeability, review decision), listing **unresolved review threads**, replying to and resolving threads, creating/editing PRs, submitting reviews, merging/closing PRs, deleting remote branches, searching code across the org, and filtering my review queue by front-end file criteria.

> Bitbucket-hosted repos → use **`bitbucket-workflow`**. Renovate consolidation → **`renovate-workflow`**.

## When to Use Me

- The `origin` remote points to `github.com` (e.g. `git@github.com:$GH_ORG/$GH_ANDROMEDA_REPO.git`)
- "Look at the PR for this ticket", "what are the review remarks", "reply/resolve the comments"
- Creating, updating, reviewing, merging, closing PRs on GitHub
- Cleaning up stale PRs / remote branches
- Searching code across a GitHub org
- Removing myself as reviewer from PRs that don't touch front-end code

## MANDATORY Safety Protocol

Every **write** action needs explicit user confirmation first. Show exactly what will happen (PR number, title, branch, comment text), then wait.

Write actions include: `gh pr create`, `gh pr edit`, `gh pr ready`, `gh pr review` (approve / request-changes / comment), replying to review comments, resolving/unresolving threads, `gh pr merge`, `gh pr close`, removing reviewers, deleting branches.

Closing/merging a PR and deleting its branch are **two separate steps, each with its own confirmation**. NEVER use `--delete-branch` unless the user explicitly agreed to branch deletion. NEVER force-push without explicit request.

Read-only actions (view, list, diff, checks, api GET, search) need no confirmation.

---

## Prerequisites

### Auth check (always first)

```bash
gh auth status
```

Expected: `✓ Logged in to github.com account <login> (GH_TOKEN)` with scopes including `repo` and `read:org`.

**If not authenticated / 401 / "Bad credentials":** `GH_TOKEN` has previously been badly configured in the environment, and an env token overrides `gh`'s stored keyring login. Troubleshoot in this order:

1. Test in a **fresh shell** (picks up corrected profile files):
   ```bash
   zsh -l -c 'gh auth status'
   ```
2. Test without the env token (falls back to the keyring login):
   ```bash
   env -u GH_TOKEN -u GITHUB_TOKEN gh auth status
   ```
   If that works, the env token is the problem -- tell the user to fix/remove `GH_TOKEN` in their shell profile (`~/.zshrc`, `~/.profile-opencode`, ...). Meanwhile prefix commands with `env -u GH_TOKEN -u GITHUB_TOKEN`.
3. Nothing works → ask the user to run `gh auth login` themselves (interactive; never run it on their behalf).

**SSO:** $GH_ORG may enforce SAML SSO. A `Resource protected by organization SAML enforcement` error means the token must be SSO-authorized for the org in GitHub → Settings → Developer settings → Tokens → *Configure SSO*.

Never print the token value.

### Noisy hint output

`gh pr view` currently prints a multi-line `hint: ... gh event listen ...` block to **stderr**. Append `2>/dev/null` when parsing output (but drop it when debugging failures).

### Owner / repo detection

```bash
gh repo view --json nameWithOwner --jq .nameWithOwner   # e.g. $GH_ORG/$GH_ANDROMEDA_REPO
```

Or parse `git remote get-url origin`:

```
git@github.com:OWNER/REPO.git
https://github.com/OWNER/REPO.git
```

In `gh api` paths you can use the placeholders `{owner}` and `{repo}` -- `gh` fills them from the current repo.

---

## Workflow: Find the PR for a Ticket / Branch

```bash
# PR for the current branch
gh pr view --json number,title,url 2>/dev/null

# By ticket key (title/body search)
gh pr list --state all --search "PROJ-97 in:title" --json number,title,state,headRefName,url

# By branch
gh pr list --state all --head feature/PROJ-97-some-description --json number,title,state,url
```

If the branch name contains a ticket key (`feature/PROJ-97-...`), extract it and search by it when no PR exists for the branch.

---

## Workflow: PR Overview

```bash
gh pr view <N> --json number,title,state,isDraft,url,author,baseRefName,headRefName,\
reviewDecision,reviewRequests,mergeable,mergeStateStatus,additions,deletions,changedFiles,statusCheckRollup 2>/dev/null

gh pr checks <N>                 # CI status table
gh pr diff <N> --name-only       # changed files
gh pr diff <N> -- <path>         # (or: gh pr diff <N> | filterdiff) diff for files
```

Present: state/draft, base ← head, size, `mergeable` (`CONFLICTING` → needs rebase/merge from base), checks (pass/fail), `reviewDecision` (`APPROVED`, `CHANGES_REQUESTED`, `REVIEW_REQUIRED`, empty), and number of unresolved threads.

**Note:** reviews with state `COMMENTED` and an empty body mean the feedback lives in inline comments -- always fetch threads.

---

## Workflow: Review Threads (Inline Remarks)

REST does not expose resolution state -- use **GraphQL** to list threads with `isResolved`:

```bash
gh api graphql -f query='
query($o:String!,$r:String!,$n:Int!){
  repository(owner:$o,name:$r){
    pullRequest(number:$n){
      reviewThreads(first:100){
        nodes{
          id isResolved isOutdated path line
          comments(first:20){ nodes{ databaseId author{login} body createdAt } }
        }
      }
    }
  }
}' -f o=<OWNER> -f r=<REPO> -F n=<N> \
--jq '.data.repository.pullRequest.reviewThreads.nodes[] | select(.isResolved|not)
  | "\(.id) \(.path):\(.line) #\(.comments.nodes[0].databaseId)\n" + ([.comments.nodes[] | "  [\(.author.login)] \(.body|gsub("\n";" "))"]|join("\n"))'
```

- `id` (`PRRT_...`) → needed to resolve the thread
- `comments.nodes[0].databaseId` → needed to reply via REST
- Drop the `select(...)` to include resolved threads

Present as a numbered table: `# | file:line | reviewer | remark | status`.

Flat REST alternative (no resolution info):

```bash
gh api --paginate repos/{owner}/{repo}/pulls/<N>/comments \
  --jq '.[] | "#\(.id) [\(.user.login)] \(.path):\(.line // .original_line) reply_to=\(.in_reply_to_id // "-")\n  \(.body)"'
```

Top-level (conversation) comments: `gh pr view <N> --comments` or `gh api repos/{owner}/{repo}/issues/<N>/comments`.

### Working through remarks

For each remark: read the referenced code (`file:line` on the PR head), propose a fix or a reply, get the user's decision, implement, verify (lint/test via `nx`), then -- with confirmation -- reply and/or resolve. Track each remark as a todo.

### Reply to a review comment (confirm first)

```bash
gh api -X POST repos/{owner}/{repo}/pulls/<N>/comments/<COMMENT_DATABASE_ID>/replies \
  -f body='Done in <sha> -- removed the unused constructor across all components.'
```

### Resolve / unresolve a thread (confirm first)

```bash
gh api graphql -f query='mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{isResolved}}}' -f id=<PRRT_ID>
gh api graphql -f query='mutation($id:ID!){unresolveReviewThread(input:{threadId:$id}){thread{isResolved}}}' -f id=<PRRT_ID>
```

Convention: when a fix is pushed, reply with the commit SHA and resolve. When the remark is a discussion/opinion (no code change), reply only and let the reviewer resolve.

### Top-level PR comment (confirm first)

```bash
gh pr comment <N> --body "..."
```

---

## Workflow: Create / Update a PR

### Title convention: must start with the Jira ticket key

```
<TICKET-KEY> <commit message or description>
PROJ-44 feat(theme): add anchor color examples
```

Extract the key from the branch name (`feature/PROJ-44-...`).

### Create (confirm first)

Before creating: `git status`, `git log --oneline origin/<base>..HEAD`, `git diff origin/<base>...HEAD --stat`, ensure the branch is pushed (`git push -u origin HEAD`).

```bash
gh pr create --base master --head <branch> \
  --title "PROJ-97 Promote Phase 1 @toec libraries to @ndro" \
  --body-file /tmp/opencode/pr-body.md \
  --reviewer <login1>,<login2> [--draft]
```

Return the PR URL to the user.

### Edit (confirm first)

```bash
gh pr edit <N> --title "..." --body-file ... --add-reviewer <login> --remove-reviewer <login> --add-label <l>
gh pr ready <N>            # draft → ready
gh pr ready <N> --undo     # ready → draft
```

### Merge conflicts (`mergeable: CONFLICTING`)

Ask the user whether to **merge** `origin/<base>` into the branch or **rebase** (rebase needs a force-push → explicit permission, use `--force-with-lease`). Default to merge:

```bash
git fetch origin && git merge origin/master
# resolve conflicts, run nx affected lint/test/build, commit, push
```

---

## Workflow: Review Other PRs

```bash
gh search prs --review-requested=@me --state=open --json repository,number,title,url,updatedAt
gh pr checkout <N>                                 # optional, local inspection
gh pr review <N> --approve --body "LGTM"           # confirm first
gh pr review <N> --request-changes --body "..."    # confirm first
gh pr review <N> --comment --body "..."            # confirm first
```

### Filter review queue: remove myself from non-FE PRs

Front-end rules are identical to `bitbucket-workflow` (path contains `ngclient/`; extensions `.html .ts .tsx .js .mjs .cjs .scss .css .less`; config files `package.json`, lock files, `.npmrc`, `angular.json`, `nx.json`, `project.json`, `tsconfig*.json`, `playwright.config.ts`, `jest.config.*`, `karma.conf.js`).

1. List PRs: `gh search prs --review-requested=@me --state=open --json repository,number,title`
2. Per PR: `gh pr diff <N> -R <owner/repo> --name-only` (for huge PRs: `gh api --paginate repos/<o>/<r>/pulls/<N>/files --jq '.[].filename'`)
3. Classify; present NO-FE candidates as a table; **ask for confirmation**
4. Remove: `gh pr edit <N> -R <owner/repo> --remove-reviewer @me` (or via API: `gh api -X DELETE repos/<o>/<r>/pulls/<N>/requested_reviewers -f 'reviewers[]=<my-login>'`)
5. Report results

Note: if the request came via a **team** review request, removing yourself is not possible -- report it.

---

## Workflow: Close / Merge PRs and Delete Branches

### Step A: Close or merge (confirm first)

Present `# | title | head branch | state`, then:

```bash
gh pr close <N> [--comment "Superseded by #..."]
gh pr merge <N> --squash|--merge|--rebase    # respect repo settings; ask which
```

### Step B: Delete remote branches (separate confirmation)

> The following remote branches are left over: `renovate/...`. Delete them?

```bash
git push origin --delete <branch>
# or: gh api -X DELETE repos/{owner}/{repo}/git/refs/heads/<branch>
```

### Renovate / bot PRs

```bash
gh pr list --state open --author app/renovate --json number,title,headRefName,createdAt
gh pr list --state open --search "head:renovate/" --json number,title,headRefName
```

Highlight `[SECURITY]` in titles. Independent closes/deletes may run in parallel.

### Report

```
| PR  | Title | Closed | Branch Deleted |
|-----|-------|--------|----------------|
| #12 | ...   | Yes    | No (kept)      |
```

---

## Workflow: Search Code Across GitHub

```bash
gh search code "<TERM>" --owner $GH_ORG --json repository,path --limit 100 \
  --jq '.[] | "\(.repository.nameWithOwner): \(.path)"'
gh search code "<TERM>" --repo $GH_ORG/$GH_ANDROMEDA_REPO --extension ts
```

Group by repo with hit counts. Caveats: code search only indexes the **default branch**, has a rate limit (~10 req/min), and may miss very recent pushes. If 0 results look suspicious, mention the web UI: `https://github.com/search?q=org%3A$GH_ORG+<TERM>&type=code`.

---

## Error Handling

| Symptom | Cause / Fix |
|---|---|
| `HTTP 401 Bad credentials` | Bad `GH_TOKEN` → see Auth check (fresh shell / `env -u GH_TOKEN`) |
| `SAML enforcement` | Token not SSO-authorized for org |
| `HTTP 403` on write | Missing `repo` scope or no write permission |
| `HTTP 404` | Wrong owner/repo, or token lacks access to private repo |
| `422 Validation Failed` on reply | Replying to a reply -- use the thread's **first** comment id |
| `mergeable: UNKNOWN` | GitHub still computing; re-query after a few seconds |
| `mergeable: CONFLICTING` | Merge/rebase base branch (see above) |
| PR already closed/merged | Skip and inform user |
| Branch already deleted | Inform and continue |

---

## Quick Reference

```
Auth:            gh auth status   (bad GH_TOKEN? → zsh -l -c '...' or env -u GH_TOKEN gh ...)
Repo:            gh repo view --json nameWithOwner
PR for branch:   gh pr view --json number,title,url 2>/dev/null
PR by ticket:    gh pr list --state all --search "PROJ-97 in:title"
Overview:        gh pr view N --json state,mergeable,reviewDecision,statusCheckRollup
Checks:          gh pr checks N
Files:           gh pr diff N --name-only
Threads:         gh api graphql reviewThreads{id isResolved path line comments{databaseId body}}
Reply:           gh api -X POST repos/{owner}/{repo}/pulls/N/comments/ID/replies -f body=...
Resolve:         gh api graphql resolveReviewThread(input:{threadId:"PRRT_..."})
Create:          gh pr create --base master --title "<KEY> ..." --body-file f --reviewer a,b
Edit:            gh pr edit N --add-reviewer / --remove-reviewer / --title
Review:          gh pr review N --approve | --request-changes | --comment
Review queue:    gh search prs --review-requested=@me --state=open
Close/merge:     gh pr close N | gh pr merge N --squash
Branch delete:   git push origin --delete <branch>
Code search:     gh search code "<term>" --owner $GH_ORG
Safety:          ALWAYS confirm every write; close and branch-delete are separate confirmations
```
