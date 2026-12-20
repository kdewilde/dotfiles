---
name: stacked-pr
description: Split a large migration/rename branch into two stacked PRs - a mechanical RENAME PR (token renames like toec->ndro, package/import moves, file moves, prettier-only formatting) and a REVIEW PR with only the real changes, whose final tree is identical to the source branch. Use when the user says "stacked PR", "split into rename/review PRs", "/stacked-pr", or wants to update such a stack.
license: Apache-2.0
compatibility: opencode
metadata:
  category: git-workflow
  tools: git, bitbucket, nx
---

## What I Do

I take a SOURCE branch, which is never modified, and produce:
- `feature/<TICKET>-rename`: BASE plus 1 commit with only the mechanical changes. PR 1/2 targets BASE.
- `feature/<TICKET>-review`: 1 commit on top of the rename branch. Its tree is **exactly** the SOURCE tree. PR 2/2 targets the rename branch.

Scripts live in `~/.config/opencode/skills/stacked-pr/scripts/`. Work dir: `/tmp/opencode/stacked-pr/<TICKET>/` (contains `mid/`, `classes.json` and the worktree `wt/`). Never put scripts or artifacts inside the repo.

## Inputs

| Input | Default |
|---|---|
| source branch | current branch |
| `--base` | `origin/blessed` (ask if the repo has no `blessed`) |
| `--map a:b` (repeatable) or `--rules file.json` | ask the user. See `scripts/rules.example.json`. Case variants (`Toec`, `TOEC`) are generated automatically. |
| `--ticket` | parsed from the branch name (`[A-Z]+-\d+`) |
| scope for the commit message | taken from the source commit subject `chore(<scope>)`, otherwise `ngclient` |

## Decision rules: RENAME vs REVIEW

The rules are applied in order. Anything that is not proven mechanical goes to **REVIEW**.

**RENAME**
1. **Pure file move** (`R100`).
2. **Move with changes** (`R<100`): the move goes on the rename branch. The content is handled by rules 3-8 and the real changes stay in REVIEW.
3. **Token mapping per line**: the mapping applied to the old line gives exactly the new line (`toec→ndro`, `Toec→Ndro`, `TOEC→NDRO`).
4. **Import moves**: the same symbol now comes from a different package in the target scope, coming from the old or the target scope (`@toec/x`→`@ndro/y`, `@ndro/x`→`@ndro/y`). Handled per symbol, so split and merged imports work. New or removed symbols stay REVIEW. New import formatting is accepted.
5. **SCSS `@use`/`@forward`**: only the path changed, with the same alias, into the target scope.
6. **Whole-file prettier**: prettier (repo config) applied to the rename version gives exactly the source file.
7. **Formatting-only hunks**: the non-whitespace content of the hunk is equal after mapping. The resulting file must still be accepted by prettier, otherwise the hunk is rejected.
8. **Relative import paths** that changed only because of a move from rule 1 or 2.

**REVIEW (always)**
- New or removed symbols and lines, logic, types, signatures, templates, styles.
- `package.json`, lockfiles, `project.json`/config/asset paths.
- Added and deleted files (except moves detected by git).
- **Safety fallback**: if the rename version would have unbalanced custom HTML tags (e.g. `<toec-x>…</ndro-x>`), or the TS no longer parses, the whole file keeps its BASE content and goes to REVIEW.

## Workflow

1. `git fetch origin`. Check that SOURCE exists.
   - If `git log BASE..SOURCE` has more than 1 commit, tell the user. The review commit squashes them and uses the oldest commit's message, unless told otherwise.
   - If SOURCE is not based on the current BASE, warn: classification uses `BASE...SOURCE` (merge-base). The final tree check still compares against SOURCE.
2. Classify:
   ```bash
   python3 ~/.config/opencode/skills/stacked-pr/scripts/classify.py \
     --repo <repo> --base <base> --source <source> --out /tmp/opencode/stacked-pr/<TICKET> \
     --map toec:ndro --prettier-cwd <dir containing node_modules, e.g. <repo>/ngclient>
   ```
   This takes about 1-2 minutes because of prettier. Show the counts and the REVIEW list, with a one-line summary per file (`git diff` of mid vs source). The `why` field in `classes.json` explains special cases.
   **STOP 1: the user confirms the classification.**
3. Build the branches (the worktree lives in the work dir, the user's checkout is not touched):
   ```bash
   ~/.config/opencode/skills/stacked-pr/scripts/build_stack.sh <repo> <base> <source> \
     /tmp/opencode/stacked-pr/<TICKET> <TICKET> "<TICKET>: chore(<scope>): rename <a> to <b>"
   ```
   The script must end with `OK: … tree == …`. If it doesn't, stop and investigate.
4. Builds, from the worktree:
   - Symlink node_modules from the source checkout into `wt/<app dir>/node_modules` if it's missing.
   - Review branch: `NX_DAEMON=false NX_NO_CLOUD=true npx nx affected -t lint build --base=<base> --head=HEAD --outputStyle=static`. Without nx, ask for the build command.
   - Rename branch alone: build the main app, report only. Failures are expected and accepted, because the rename branch is never merged alone. Summarize the errors by type.
   - Switch the worktree back to the review branch afterwards.
5. Write the report to `/tmp/opencode/<TICKET>-split-report.md`: mapping, counts, REVIEW files with summaries, build results.
   **STOP 2: the user confirms before anything is pushed or any PR is created.**
6. Push and create the PRs:
   - `git push --force-with-lease origin feature/<TICKET>-rename feature/<TICKET>-review` (push from the worktree).
   - Find the Bitbucket repo:
     - The remote URL slug can be an alias (e.g. `prja/repo-c-old` is really `PRJB/repo-c`).
     - Use `bitbucket_getDashboardPullRequests` to find the existing PR for SOURCE and take its `fromRef.repository`.
     - Or call `bitbucket_getRepository` with the remote's project/slug and use the returned project key and slug.
   - Check that the pushed commit hashes match with `bitbucket_getCommits`.
   - `bitbucket_getRequiredReviewers` (source = rename, target = base). Remove the PR author (yourself) from the list.
   - Create the PRs:
     - **PR 1/2**: `<TICKET> [1/2 RENAME ONLY - quick review]: rename <a> to <b>`, rename → base.
     - **PR 2/2**: `<TICKET> [2/2 REVIEW]: <original subject without ticket prefix and type(scope)>`, review → rename.
     - Descriptions:
       - First line, bold: PR 1/2 "**Mechanical changes only. Skim and approve. The real changes are in #<2/2>.**"; PR 2/2 "**This is the PR to review. It builds on #<1/2> (rename only).**" (create 1/2 first, then 2/2, then update 1/2 with the 2/2 number).
       - Both mention "stacked PR n/2, split from #<original PR>".
       - PR 1/2 lists the applied rules and states **it does not build on its own; merge together with / before 2/2**.
       - PR 2/2 lists the real changes grouped by theme, says the final tree is identical to the original PR, and gives the lint/build result.
   - **If the PRs already exist** (re-run / "update the PRs"):
     - Force-push.
     - Then `bitbucket_getPullRequest` to get the current `version`. A push bumps the version, so always re-fetch it right before calling `bitbucket_updatePullRequest`.
     - Update the descriptions.
   - Report the PR links. Point out the original PR, but **do not decline it** unless the user asks.
7. Hand over the user's checkout to the review branch:
   - `git worktree remove <work dir>/wt` (a branch can only be checked out in one worktree).
   - In the user's worktree (must be clean): `git checkout feature/<TICKET>-review` (tracks origin).
   - Lock the combined SOURCE branch as a local backup: `git branch --unset-upstream <SOURCE>` and `git config branch.<SOURCE>.pushRemote no-push`.
   - Record the stack: `git config branch.feature/<TICKET>-review.stackedPrRename feature/<TICKET>-rename`.

## Committing on a stack (later changes)

Detect a stack with `git config --get branch.<current>.stackedPrRename`.
- Normal changes: commit on the review branch, push only that branch (`git push`). Verify with `bitbucket_getPullRequest` that `fromRef.latestCommit` matches.
- Rename-only changes (check with classify rules 3-8): suggest committing on the rename branch instead: `git checkout <rename>`, commit, `git checkout <review> && git rebase --update-refs <rename>`, then `git push --force-with-lease origin <rename> <review>`.
- Mixed: split the change over both branches the same way.
- If the current branch has `pushRemote=no-push` (the old combined branch): stop and offer to move the commits to the review branch (cherry-pick). Never push the combined branch.

## Re-runs

Use the same work dir. Re-run classify (it overwrites `mid/`), then build_stack (it resets both branches), then the builds, then push and update the PRs.

If the user asks for an extra rule (e.g. "treat X as rename"):
- Prefer extending `classify.py` generically.
- For one-off overrides, copy the source version into `mid/<file>` and move the path from `review` to `rename` in `classes.json`.
- Then re-run `build_stack.sh`.

## Gotchas

- `git add <explicit paths>` fails on ignored symlinks such as `node_modules`. The scripts use `git add -A`.
- If a worktree from a previous run is dirty, `build_stack.sh` aborts. Run `git -C <wt> checkout -f .` first.
- The rename version is built line by line, so it can break a template. The HTML and TS safety checks catch the common cases. The rename branch build is only informative.
- Never modify SOURCE, never push without STOP 2, never create PRs without STOP 2.
