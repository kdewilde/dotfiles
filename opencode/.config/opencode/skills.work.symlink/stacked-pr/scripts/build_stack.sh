#!/usr/bin/env bash
# Build the stacked branches from classify.py output. Never touches SOURCE.
# Usage: build_stack.sh <repo> <base> <source> <out-dir> <ticket> <rename-msg> [review-msg]
#   creates/resets  feature/<ticket>-rename  (base + 1 commit with OUT/mid rename versions)
#                   feature/<ticket>-review  (1 commit on top, tree == source)
#   in worktree     <out-dir>/wt
set -euo pipefail
REPO=$1 BASE=$2 SRC=$3 OUT=$4 TICKET=$5 RMSG=$6
RVMSG=${7:-$(git -C "$REPO" log --reverse --format=%B "$BASE..$SRC" | sed -n '1p')}
RB="feature/${TICKET}-rename" VB="feature/${TICKET}-review" WT="$OUT/wt"

if [ ! -d "$WT" ]; then git -C "$REPO" worktree add -q --detach "$WT" "$BASE"; fi
cd "$WT"
[ -z "$(git status --porcelain)" ] || { echo "worktree $WT is dirty"; exit 1; }

git checkout -q -B "$RB" "$BASE"
python3 - "$OUT" <<'EOF' | while IFS= read -r p; do mkdir -p "$(dirname "$p")"; cp "$OUT/mid/$p" "$p"; done
import json,sys;c=json.load(open(sys.argv[1]+'/classes.json'))
print('\n'.join(p for p in c['rename']+c['review'] if p not in c['added'] and p not in c['deleted']))
EOF
python3 -c "import json,sys;print('\n'.join(json.load(open(sys.argv[1]+'/classes.json'))['delete']))" "$OUT" \
  | while IFS= read -r p; do if [ -n "$p" ]; then git rm -q --cached --ignore-unmatch -- "$p"; rm -f -- "$p"; fi; done
git add -A            # ignored files (node_modules symlinks) are never staged
git commit -qm "$RMSG"

git checkout -q -B "$VB"
git restore --source="$SRC" --staged --worktree -- .
git add -A
git commit -qm "$RVMSG"

echo "rename: $(git diff --shortstat "$BASE" "$RB")"
echo "review: $(git diff --shortstat "$RB" "$VB")"
if [ -n "$(git diff "$SRC" "$VB")" ]; then echo "FAIL: $VB tree != $SRC"; exit 2; fi
echo "OK: $VB tree == $SRC"
