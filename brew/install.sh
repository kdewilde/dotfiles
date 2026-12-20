#!/usr/bin/env bash
#
# Ensure Homebrew (brew) is installed.
# install-description: Install Homebrew (Linuxbrew/macOS)
#
# Idempotent: exits 0 without changes if brew is already present (on PATH
# or at a known prefix), or if the platform is not supported (only Linux
# and macOS are handled; native Windows is not). On Linux this installs
# Linuxbrew interactively (ENTER + sudo password prompts) when run from
# a terminal: running this installer is the consent. (--yes / ASSUME_YES=1
# are accepted for compatibility with script/install's pass-through
# args, and ignored.)

set -uo pipefail

info () { printf "  [ .. ] %s\n" "$1"; }
success () { printf "  [ OK ] %s\n" "$1"; }
warn () { printf "  [WARN] %s\n" "$1" >&2; }

# Print the brew binary path if brew is on PATH or at a known prefix.
find_brew () {
  if command -v brew >/dev/null 2>&1; then
    command -v brew
    return 0
  fi
  local candidate
  for candidate in \
    /home/linuxbrew/.linuxbrew/bin/brew \
    /opt/homebrew/bin/brew \
    /usr/local/bin/brew
  do
    if [ -x "$candidate" ]; then
      printf '%s\n' "$candidate"
      return 0
    fi
  done
  return 1
}

if brew_path=$(find_brew); then
  eval "$("$brew_path" shellenv)"
  success 'brew already installed, skipping'
  exit 0
fi

# Only Linux (Linuxbrew) and macOS are handled for now.
case "$(uname -s)" in
  Linux|Darwin) ;;
  *)
    warn 'brew not found and platform is not Linux/macOS; skipping'
    exit 0
    ;;
esac

info 'brew not found; installing Homebrew'
# Not NONINTERACTIVE=1: upstream then uses `sudo -n` (never prompts, and
# invalidates any cached sudo timestamp), so Linux installs fail with
# "Insufficient permissions" unless sudo is passwordless. Interactive
# mode prompts when run from a terminal; upstream itself falls back to
# non-interactive when stdin is not a TTY. Unset any inherited value.
if ! env -u NONINTERACTIVE /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"; then
  warn 'Homebrew installation failed'
  exit 1
fi

hash -r
if brew_path=$(find_brew); then
  eval "$("$brew_path" shellenv)"
  success 'brew now installed'
else
  warn 'brew still not found after install'
  exit 1
fi
