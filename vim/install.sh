#!/usr/bin/env bash
#
# Ensure vim has +clipboard (see readme.md in this directory).
# install-description: Ensure vim has +clipboard
# Debian/Ubuntu's default vim is built -clipboard; vim-gtk3 provides +clipboard.
#
# Idempotent: exits 0 without changes if +clipboard is already present,
# or if installing is not supported on this platform. No confirmation
# prompt: running this installer is the consent; sudo will prompt for a
# password. (--yes / ASSUME_YES=1 are accepted for compatibility.)

set -uo pipefail

info () { printf "  [ .. ] %s\n" "$1"; }
success () { printf "  [ OK ] %s\n" "$1"; }
warn () { printf "  [WARN] %s\n" "$1" >&2; }

if command -v vim >/dev/null 2>&1 && vim --version 2>/dev/null | grep -Fq -- '+clipboard'; then
  success 'vim already has +clipboard, skipping'
  exit 0
fi

# Only apt-based distros are handled for now.
# Fedora: vim-X11 (run vimx), Arch: gvim -- see readme.md.
if ! command -v apt-get >/dev/null 2>&1; then
  warn 'vim lacks +clipboard and apt-get not found; skipping (see vim/readme.md)'
  exit 0
fi

info 'vim lacks +clipboard; installing vim-gtk3 (provides +clipboard)'
sudo apt-get update || { warn 'apt-get update failed'; exit 1; }
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y vim-gtk3 || { warn 'apt-get install vim-gtk3 failed'; exit 1; }

hash -r
if command -v vim >/dev/null 2>&1 && vim --version 2>/dev/null | grep -Fq -- '+clipboard'; then
  success 'vim now has +clipboard'
else
  warn 'vim still lacks +clipboard after install'
  exit 1
fi
