---
description: Split a branch into stacked rename + review PRs (e.g. toec->ndro) and create them on Bitbucket
---

Load the `stacked-pr` skill and follow its workflow exactly, including both STOP points.

Arguments: $ARGUMENTS
Format: `[source-branch] [--base origin/blessed] [--map a:b ...] [--rules file.json] [--ticket KEY]`

Current branch: !`git branch --show-current`
Recent source commits: !`git log --oneline -5`

Defaults:
- source = the current branch
- base = origin/blessed
- ticket = parsed from the branch name
- If no `--map`/`--rules` is given, ask which token mapping to use (suggest `toec:ndro` if the diff contains it).

Create the Bitbucket PRs at the end, or update them if they already exist. Never modify the source branch.
