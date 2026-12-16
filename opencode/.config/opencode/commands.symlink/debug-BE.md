---
description: Diagnose the dekit backend log of the current project/worktree and propose a fix (no edits without approval)
---
Project root: !`git rev-parse --show-toplevel 2>/dev/null || pwd`

Log files:
!`ls -la "$(git rev-parse --show-toplevel 2>/dev/null || pwd)"/build/dekit-logs/ 2>&1`

Recent errors (backend log):
!`f="$(git rev-parse --show-toplevel 2>/dev/null || pwd)/build/dekit-logs/backend-$(basename "$(git rev-parse --show-toplevel 2>/dev/null || pwd)").log"; [ -f "$f" ] && grep -n -E "ERROR|Caused by|Exception" "$f" | tail -60 || echo "NO LOG FILE: $f"`

Last lines:
!`f="$(git rev-parse --show-toplevel 2>/dev/null || pwd)/build/dekit-logs/backend-$(basename "$(git rev-parse --show-toplevel 2>/dev/null || pwd)").log"; [ -f "$f" ] && tail -80 "$f"`

Extra context from the user: $ARGUMENTS

The log is written by the dekit `backend` task (tee of console output, overwritten on each start). Other task logs (flyway, migrate-mongo) live in the same folder.

Steps:
1. If there is NO LOG FILE: tell the user to run `dekit restart backend` (dekit.yaml must use the tee'd cmd) and stop.
2. Find the most recent distinct error. Use Read/Grep on the log (by line number) to get the full stack trace, the `Caused by` chain, and the request/endpoint that triggered it.
3. Locate the first stack frame in our own code (our company / project packages, not spring/tomcat/hibernate) and read that source and related config (application-*.yml, profiles from dekit.yaml).
4. Diagnose the root cause concisely. Classify it as CODE or ENVIRONMENT (downstream service down, auth/token, DB/migration, local config, VPN).
5. Propose a fix:
   - CODE: show a concrete diff with file:line references.
   - ENVIRONMENT: give the exact steps/commands for the user.
6. STOP. Do NOT edit any files, run migrations, or restart anything. Ask the user to review and approve.

Only after explicit approval: apply the fix, run `dekit restart backend` then `dekit wait backend`, re-check the log for the error, and summarise the result.
