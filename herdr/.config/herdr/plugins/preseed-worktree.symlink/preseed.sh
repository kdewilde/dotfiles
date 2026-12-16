#!/usr/bin/env bash
# Pre-seed a git worktree from its main repository.
#
# Usage:
#   preseed.sh                 # herdr hook mode: reads HERDR_PLUGIN_EVENT_JSON
#   preseed.sh <worktree-dir>  # manual mode
#
# What to seed is defined in ~/.config/herdr/projects.secret.list
# ([*] section + [<repo-folder-name>] section) plus personal ignores
# from <repo>/.git/info/exclude. Never overwrites existing files.
set -uo pipefail
shopt -s nullglob globstar dotglob

LIST_FILE="${PRESEED_LIST:-$HOME/.config/herdr/projects.secret.list}"
log() { echo "[preseed-worktree] $*" >&2; }

CHECKOUT_PATH="${1:-}"
REPO_ROOT=""

if [[ -z "$CHECKOUT_PATH" && -n "${HERDR_PLUGIN_EVENT_JSON:-}" ]]; then
  log "event: $HERDR_PLUGIN_EVENT_JSON"
  IFS=$'\t' read -r CHECKOUT_PATH REPO_ROOT < <(python3 - <<'PY'
import os, json
d = json.loads(os.environ.get('HERDR_PLUGIN_EVENT_JSON') or '{}')
def find(o, keys):
    if isinstance(o, dict):
        for k in keys:
            if isinstance(o.get(k), str) and o[k]:
                return o[k]
        for v in o.values():
            r = find(v, keys)
            if r: return r
    elif isinstance(o, list):
        for v in o:
            r = find(v, keys)
            if r: return r
    return ''
print(find(d, ['checkout_path', 'worktree_path', 'path', 'identity_cwd', 'cwd']) + '\t' + find(d, ['repo_root']))
PY
)
fi

if [[ -z "$CHECKOUT_PATH" || ! -d "$CHECKOUT_PATH" ]]; then
  log "no valid worktree path (got '${CHECKOUT_PATH}'), nothing to do"
  exit 0
fi
CHECKOUT_PATH=$(cd "$CHECKOUT_PATH" && pwd -P)

if [[ -z "$REPO_ROOT" || ! -d "$REPO_ROOT" ]]; then
  common=$(git -C "$CHECKOUT_PATH" rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)
  [[ -n "$common" ]] && REPO_ROOT=$(dirname "$common")
fi
if [[ -z "$REPO_ROOT" || ! -d "$REPO_ROOT" ]]; then
  log "could not determine repo root for $CHECKOUT_PATH"
  exit 0
fi
REPO_ROOT=$(cd "$REPO_ROOT" && pwd -P)
if [[ "$REPO_ROOT" == "$CHECKOUT_PATH" ]]; then
  log "$CHECKOUT_PATH is the main repo itself, nothing to do"
  exit 0
fi

PROJECT=$(basename "$REPO_ROOT")
log "worktree=$CHECKOUT_PATH repo=$REPO_ROOT project=$PROJECT list=$LIST_FILE"

LINKS=() COPIES=()

# 1. Entries from the list file: [*] + [<project>]
if [[ -f "$LIST_FILE" ]]; then
  section=""
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%%#*}"
    line="$(echo "$line" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
    [[ -z "$line" ]] && continue
    if [[ "$line" =~ ^\[(.+)\]$ ]]; then section="${BASH_REMATCH[1]}"; continue; fi
    [[ "$section" == "*" || "$section" == "$PROJECT" ]] || continue
    if [[ "$line" == link:* ]]; then
      LINKS+=("$(echo "${line#link:}" | sed 's/^[[:space:]]*//')")
    else
      COPIES+=("$line")
    fi
  done < "$LIST_FILE"
else
  log "list file $LIST_FILE not found"
fi

# 2. Personal ignores (.git/info/exclude + core.excludesFile)
excl_args=()
[[ -f "$REPO_ROOT/.git/info/exclude" ]] && excl_args+=(--exclude-from="$REPO_ROOT/.git/info/exclude")
gx=$(git -C "$REPO_ROOT" config --get core.excludesFile 2>/dev/null || true)
gx="${gx/#\~/$HOME}"
[[ -n "$gx" && -f "$gx" ]] && excl_args+=(--exclude-from="$gx")
if ((${#excl_args[@]})); then
  while IFS= read -r f; do [[ -n "$f" ]] && COPIES+=("$f"); done \
    < <(git -C "$REPO_ROOT" ls-files --others --ignored "${excl_args[@]}" 2>/dev/null \
        | grep -vE '(^|/)(node_modules|target|dist)/')
fi

for rel in "${LINKS[@]}"; do
  src="$REPO_ROOT/$rel" dst="$CHECKOUT_PATH/$rel"
  if [[ -e "$src" && ! -e "$dst" && ! -L "$dst" && -d "$(dirname "$dst")" ]]; then
    ln -s "$src" "$dst" && echo "linked $rel"
  fi
done

cd "$REPO_ROOT" || exit 0
for pattern in "${COPIES[@]}"; do
  for rel in $pattern; do
    [[ -f "$rel" ]] || continue
    dst="$CHECKOUT_PATH/$rel"
    [[ -e "$dst" ]] && continue
    mkdir -p "$(dirname "$dst")" && cp "$rel" "$dst" && echo "copied $rel"
  done
done

exit 0
