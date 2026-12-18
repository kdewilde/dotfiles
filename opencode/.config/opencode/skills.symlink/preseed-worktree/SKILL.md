---
name: preseed-worktree
description: Manually pre-seed a git worktree (symlink node_modules, copy personal git-ignored files like dekit.yaml) and debug the herdr preseed-worktree hook. Use when a worktree is missing dekit.yaml / node_modules, or when the user says "preseed", "pre-seed this worktree", or asks why the herdr worktree hook did not run.
---

# preseed-worktree

Herdr plugin `preseed-worktree` runs on `worktree.created` and pre-seeds the new
worktree from the main repo (found via `git rev-parse --git-common-dir`).

## Locations

- Source of truth: `~/dotfiles/herdr/.config/herdr/plugins/preseed-worktree.symlink/`
  (`preseed.sh`, `herdr-plugin.toml`)
- Symlinked to: `~/.config/herdr/plugins/preseed-worktree` (via `~/dotfiles/script/symlink`)
- What gets seeded: `~/.config/herdr/projects.secret.list`
  (-> `~/dotfiles/herdr/.config/herdr/projects.secret.list.symlink`, git-ignored via `**/*.secret.*`).
  Format:
  ```ini
  [*]                 # every project
  link: node_modules  # symlink to main repo's copy
  dekit.yaml          # copy (globs allowed)
  [my-repo]             # main repo folder name
  app/src/main/resources/application-local-values.yml
  ```
  Entries are skipped when missing in the main repo or already present in the worktree.
  Files matching `<repo>/.git/info/exclude` (personal ignores) are copied automatically.
  To add a file: append it under the right `[project]` section, then re-run the preseed.

## 1. Run the preseed manually

Idempotent — never overwrites existing files, so it is always safe to run:

```bash
~/.config/herdr/plugins/preseed-worktree/preseed.sh <worktree-path>
# e.g. for the current directory:
~/.config/herdr/plugins/preseed-worktree/preseed.sh "$PWD"
```

stdout lists what was linked/copied; stderr (`[preseed-worktree] ...`) shows the
resolved worktree + repo root. No "linked"/"copied" lines = everything already present
or missing in the main repo.

## 2. Read the hook log

```bash
herdr plugin list          # confirm preseed-worktree is linked + enabled
herdr plugin log list      # JSON: one entry per hook run
```

Pretty-print only this plugin's runs:

```bash
herdr plugin log list | python3 -c '
import sys, json
for l in json.load(sys.stdin)["result"]["logs"]:
    if l["plugin_id"] == "preseed-worktree":
        print(l["log_id"], l["event"], l["status"], "exit", l["exit_code"])
        print(" stdout:", l["stdout"].strip()); print(" stderr:", l["stderr"].strip())'
```

stderr contains the raw `HERDR_PLUGIN_EVENT_JSON` payload (`event: {...}`) — use it
to check the field names if path detection fails ("no valid worktree path").

## 3. Troubleshooting

- Plugin not listed: `herdr plugin link ~/.config/herdr/plugins/preseed-worktree`
- Changed the manifest (`herdr-plugin.toml`): `herdr plugin unlink preseed-worktree`
  then link again. Changes to `preseed.sh` are picked up immediately.
- Symlinks missing after a fresh machine: `cd ~/dotfiles && script/symlink`
- Simulate a hook run:
  `HERDR_PLUGIN_EVENT_JSON='{"worktree":{"checkout_path":"<path>"}}' ~/.config/herdr/plugins/preseed-worktree/preseed.sh`
