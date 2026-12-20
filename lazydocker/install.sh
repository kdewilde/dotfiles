#!/usr/bin/env bash
#
# Ensure lazydocker is installed via Homebrew.
# install-description: Install lazydocker via Homebrew
# install-requires: brew
#
# Idempotent: exits 0 without changes if lazydocker is already present,
# or if brew is not found (warn + skip, so a missing brew does not fail
# the whole run; brew/install.sh is responsible for installing brew).
# Note script/install runs each installer as a separate subprocess, so
# brew must be located and put on PATH here, not just in brew/install.sh.

set -uo pipefail

info () { printf "  [ .. ] %s\n" "$1"; }
success () { printf "  [ OK ] %s\n" "$1"; }
warn () { printf "  [WARN] %s\n" "$1" >&2; }

brew_path=''
if command -v brew >/dev/null 2>&1; then
  brew_path=$(command -v brew)
else
  for candidate in \
    /home/linuxbrew/.linuxbrew/bin/brew \
    /opt/homebrew/bin/brew \
    /usr/local/bin/brew
  do
    if [ -x "$candidate" ]; then
      brew_path="$candidate"
      break
    fi
  done
fi

if [ -z "$brew_path" ]; then
  warn 'brew not found; skipping lazydocker install (see brew/install.sh)'
  exit 0
fi

eval "$("$brew_path" shellenv)"
hash -r

if command -v lazydocker >/dev/null 2>&1; then
  success 'lazydocker already installed, skipping'
  exit 0
fi

info 'installing lazydocker via Homebrew'
brew install jesseduffield/lazydocker/lazydocker || { warn 'brew install lazydocker failed'; exit 1; }

hash -r
if command -v lazydocker >/dev/null 2>&1; then
  success 'lazydocker now installed'
else
  warn 'lazydocker still not found after install'
  exit 1
fi
