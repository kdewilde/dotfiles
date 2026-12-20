---
description: Pre-seed the current worktree (node_modules link, dekit.yaml, personal ignored files) via the herdr preseed script
---

Preseed run for the current directory (idempotent, never overwrites):

!`~/.config/herdr/plugins/preseed-worktree/preseed.sh "$PWD" 2>&1`

User arguments: $ARGUMENTS

Instructions:
- If $ARGUMENTS is empty, the output above is the result. Summarize briefly what was linked/copied (or that nothing was needed) and stop.
- If $ARGUMENTS contains a path, ignore the output above and run
  `~/.config/herdr/plugins/preseed-worktree/preseed.sh <path>` with bash, then summarize.
- If the script failed or reported "no valid worktree path", load the `preseed-worktree` skill and troubleshoot.
- To seed additional files, they must be added to `~/.config/herdr/projects.secret.list` first (see the `preseed-worktree` skill).
