#!/usr/bin/env bash
# Apply Omarchy keyboard-control patches to a Herdr checkout and/or install helper scripts.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_HERDR_VERSION="v0.9.5"
if [[ -f "$REPO_DIR/HERDR_VERSION" ]]; then
	TARGET_HERDR_VERSION="$(tr -d '[:space:]' <"$REPO_DIR/HERDR_VERSION")"
fi

HERDR_REPO=""
INSTALL_CONFIG=false
REMOVE_CONFIG=false
STOCK_MODE=false
INSTALL_CHEATSHEET=false
INSTALL_HELPERS=false
APPLY_PATCHES=false
DRY_RUN=false
FORCE=false

usage() {
	cat <<EOF
Usage: ./install.sh [OPTIONS]

Target Herdr version: $TARGET_HERDR_VERSION

Options:
  --config             Merge keybindings into ~/.config/herdr/config.toml non-destructively
  --remove-config      Remove managed omarchy-herdr-patches blocks from ~/.config/herdr/config.toml
  --stock              With --config, apply stock Herdr $TARGET_HERDR_VERSION bindings only
  --cheatsheet         Install config/tui_herdr.json to ~/.local/share/omarchy-cheatsheet/shortcuts/
  --helpers            Install bin/herdr-last-tab and bin/herdr-workspace-shift to ~/.local/bin
  --apply-to <dir>     Apply patches/*.patch to a Herdr $TARGET_HERDR_VERSION checkout via git am --3way
  --force              Override the $TARGET_HERDR_VERSION checkout check for --apply-to
  --dry-run            Show what would run without modifying files
  -h, --help           Show this help
EOF
}

while [[ $# -gt 0 ]]; do
	case "$1" in
	--config)
		INSTALL_CONFIG=true
		shift
		;;
	--remove-config)
		REMOVE_CONFIG=true
		shift
		;;
	--stock)
		STOCK_MODE=true
		shift
		;;
	--cheatsheet)
		INSTALL_CHEATSHEET=true
		shift
		;;
	--helpers)
		INSTALL_HELPERS=true
		shift
		;;
	--apply-to)
		HERDR_REPO="${2:?--apply-to requires a directory}"
		APPLY_PATCHES=true
		shift 2
		;;
	--force)
		FORCE=true
		shift
		;;
	--dry-run)
		DRY_RUN=true
		shift
		;;
	-h | --help)
		usage
		exit 0
		;;
	*)
		echo "Unknown option: $1" >&2
		usage >&2
		exit 2
		;;
	esac
done

if $INSTALL_CONFIG && $REMOVE_CONFIG; then
	echo "Error: --config and --remove-config cannot be used together." >&2
	exit 2
fi

if ! $INSTALL_CONFIG && ! $REMOVE_CONFIG && ! $INSTALL_CHEATSHEET && ! $INSTALL_HELPERS && ! $APPLY_PATCHES; then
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

if $INSTALL_CONFIG; then
	cfg_args=(config --apply)
	if $STOCK_MODE; then
		cfg_args+=(--stock)
	fi
	if $DRY_RUN; then
		cfg_args+=(--dry-run)
	fi
	python3 "$REPO_DIR/scripts/configure-herdr.py" "${cfg_args[@]}"
fi

if $REMOVE_CONFIG; then
	cfg_args=(config --remove)
	if $DRY_RUN; then
		cfg_args+=(--dry-run)
	fi
	python3 "$REPO_DIR/scripts/configure-herdr.py" "${cfg_args[@]}"
fi

if $INSTALL_CHEATSHEET; then
	cs_args=(cheatsheet --apply)
	if $DRY_RUN; then
		cs_args+=(--dry-run)
	fi
	python3 "$REPO_DIR/scripts/configure-herdr.py" "${cs_args[@]}"
fi

if $INSTALL_HELPERS; then
	run install -Dm755 "$REPO_DIR/bin/herdr-last-tab" "$HOME/.local/bin/herdr-last-tab"
	run install -Dm755 "$REPO_DIR/bin/herdr-workspace-shift" "$HOME/.local/bin/herdr-workspace-shift"
fi

if $APPLY_PATCHES; then
	[[ -d "$HERDR_REPO/.git" ]] || {
		echo "Not a git checkout: $HERDR_REPO" >&2
		exit 1
	}
	current_tag="$(git -C "$HERDR_REPO" describe --tags --exact-match 2>/dev/null || true)"
	if [[ "$current_tag" != "$TARGET_HERDR_VERSION" ]] && ! $FORCE; then
		echo "Error: $HERDR_REPO is not checked out at $TARGET_HERDR_VERSION (found: ${current_tag:-untagged commit})." >&2
		echo "Run: git -C $HERDR_REPO checkout $TARGET_HERDR_VERSION" >&2
		echo "Or pass --force to override." >&2
		exit 1
	fi
	patches=("$REPO_DIR"/patches/*.patch)
	run git -C "$HERDR_REPO" am --3way "${patches[@]}"
fi
