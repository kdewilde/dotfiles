---
description: Hand off a ticket - commit & push, create the PR (GitHub - request review from Ellen Seys & Paul Moyaert), move the linked Jira ticket to In Review (ticket defaults to current branch/worktree)
---

User arguments: `$ARGUMENTS`

Context (current git branch / worktree):
- Branch: !`git rev-parse --abbrev-ref HEAD 2>/dev/null`
- Worktree dir: !`basename "$(git rev-parse --show-toplevel 2>/dev/null || pwd)"`
- Origin: !`git remote get-url origin 2>/dev/null`
- Status: !`git status --short 2>/dev/null`
- Me (JIRA_USER): !`echo "${JIRA_USER:-<unset>}"`

Do not run lint/tests/builds before committing; rely on the git hooks.

## Step 1 - Resolve the ticket key

- If `$ARGUMENTS` contains a ticket key (`[A-Za-z]+-\d+`, case-insensitive), use it (uppercased). The rest of `$ARGUMENTS` is extra context for the commit message / PR description.
- Otherwise take the first match from the branch name, then from the worktree dir name (e.g. `feature-ndro-114-...` -> `NDRO-114`).
- If nothing matches, continue without Jira (skip Step 5 and the ticket prefix).
- If a key was found, fetch it with `jira_getIssue(issueKey, fields: ["summary","status"])` to use the summary in the PR title. If it doesn't exist, warn and continue without Jira.

## Step 2 - Commit

- If on the default branch (`master`/`main`), stop and ask me; never hand off from it.
- Inspect `git status`, `git diff`, `git diff --staged` and `git log --oneline -10`.
- Stage only files that belong to the work. Never stage secrets (`.env`, tokens), personal git-ignored files (`dekit.yaml`) or symlinked `node_modules`. If unsure about a file, ask.
- Commit message: match the style of recent commits, prefixed with the ticket key (e.g. `NDRO-114: add foo input to bar`).
- Nothing to commit -> skip.
- If a hook rejects the commit: fix the issue and create a new commit. Never `--amend`, never `--no-verify`.

## Step 3 - Push

- `git push -u origin HEAD`.
- If the pre-push hook fails (e.g. `check-changelog-bump.mjs`), report the error, fix it if obvious (new commit), and retry once; otherwise stop and report. Never force-push.

## Step 4 - Create the PR

Determine the host from the origin URL.

### GitHub (`github.com`)

Load the `github-workflow` skill.

- Existing PR for the branch (`gh pr view --json url,state`) and it is OPEN -> reuse it; just make sure the reviewers below are requested (`gh pr edit --add-reviewer ...`).
- Otherwise create it, ready for review (not draft), against the repo default branch:
  ```bash
  gh pr create --base <default-branch> --head <branch> \
    --title "<KEY>: <Jira summary>" \
    --body "<body>" \
    --assignee @me \
    --reviewer SeysE_basf,MoyaerP_basf
  ```
  - Reviewers: `SeysE_basf` = Ellen Seys, `MoyaerP_basf` = Paul Moyaert.
  - Body: short summary of the net diff vs. the base branch (review all commits on the branch, not just the last), plus the Jira link `https://$JIRA_HOST/browse/<KEY>` when there is a key.
  - Without a ticket key, derive the title from the commits.

### Bitbucket

Load the `bitbucket-workflow` skill.

- Existing open PR from this branch (`bitbucket_getPullRequests` with `at: refs/heads/<branch>`, `direction: OUTGOING`) -> reuse it.
- Otherwise `bitbucket_createPullRequest` with `fromRefId: refs/heads/<branch>`, `toRefId: refs/heads/<default-branch>`, same title/body rules as GitHub. Do not pass reviewers; Bitbucket adds default reviewers itself.

## Step 5 - Move the Jira ticket to In Review

Only when a ticket key was resolved. Load the `jira-workflow` skill and follow its conventions.

- Status already "In Review" -> skip the transition.
- Otherwise `jira_getTransitions(issueKey)` and pick the transition whose target status is "In Review" (usually "To Review"; IDs differ per project). Execute `jira_transitionIssue`. If none leads to In Review, report the available transitions and ask me.
- Post a comment with the PR link: `jira_postIssueComment(issueKey, "PR: [<title>|<PR url>]")` (skip if that PR URL is already in a comment).

## Step 6 - Summary

Print briefly: commit SHA(s), branch pushed, PR URL (created or reused), reviewers, and Jira status before -> after. Note any skipped steps and why.
