#!/usr/bin/env bash
# Apply Omarchy keyboard-control patches to a Herdr checkout and/or install helper scripts.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HERDR_REPO=""
INSTALL_HELPERS=false
APPLY_PATCHES=false
DRY_RUN=false

usage() {
  cat <<'EOF'
Usage: ./install.sh [OPTIONS]

Options:
  --helpers            Install bin/herdr-last-tab and bin/herdr-workspace-shift to ~/.local/bin
  --apply-to <dir>     Apply patches/*.patch to an existing Herdr git checkout via git am --3way
  --dry-run            Show what would run without modifying files
  -h, --help           Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --helpers) INSTALL_HELPERS=true; shift ;;
    --apply-to) HERDR_REPO="${2:?--apply-to requires a directory}"; APPLY_PATCHES=true; shift 2 ;;
    --dry-run) DRY_RUN=true; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

if ! $INSTALL_HELPERS && ! $APPLY_PATCHES; then
  usage >&2
  exit 2
fi

run() {
  if $DRY_RUN; then
    printf '[dry-run]'
    printf ' %q' "$@"
    printf '\n'
  else
    "$@"
  fi
}

if $INSTALL_HELPERS; then
  run install -Dm755 "$REPO_DIR/bin/herdr-last-tab" "$HOME/.local/bin/herdr-last-tab"
  run install -Dm755 "$REPO_DIR/bin/herdr-workspace-shift" "$HOME/.local/bin/herdr-workspace-shift"
fi

if $APPLY_PATCHES; then
  [[ -d "$HERDR_REPO/.git" ]] || { echo "Not a git checkout: $HERDR_REPO" >&2; exit 1; }
  patches=("$REPO_DIR"/patches/*.patch)
  run git -C "$HERDR_REPO" am --3way "${patches[@]}"
fi
