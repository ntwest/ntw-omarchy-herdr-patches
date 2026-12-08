#!/usr/bin/env bash
# Apply Omarchy keyboard-control patches to a Herdr checkout, build/install, or uninstall.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_HERDR_VERSION="v0.9.5"
TARGET_HERDR_COMMIT="2ecf19a92fc3a7fff75b6ce3655ef04f4625ec01"
if [[ -f "$REPO_DIR/HERDR_VERSION" ]]; then
	TARGET_HERDR_VERSION="$(tr -d '[:space:]' <"$REPO_DIR/HERDR_VERSION")"
fi

HERDR_UPSTREAM_URL="https://github.com/herdrdev/herdr.git"
HERDR_REPO=""
BIN_DIR="$HOME/.local/bin"
BIN_DIR_EXPLICIT=false
INSTALL_CONFIG=false
REMOVE_CONFIG=false
STOCK_MODE=false
INSTALL_CHEATSHEET=false
INSTALL_HELPERS=false
APPLY_PATCHES=false
DO_BUILD=false
DO_UNINSTALL=false
DRY_RUN=false
FORCE=false

usage() {
	cat <<EOF
Usage: ./install.sh [OPTIONS]

Target Herdr version: $TARGET_HERDR_VERSION

Options:
  --build              Clone Herdr $TARGET_HERDR_VERSION, apply patches, build, and install everything
  --uninstall          Remove patched binary (if recorded), helpers, config, cheatsheet, and cache
  --bin-dir <dir>      Destination bin directory for --build, --helpers, and --uninstall (default: ~/.local/bin)
  --config             Merge keybindings into ~/.config/herdr/config.toml non-destructively
  --remove-config      Remove managed ntw-omarchy-herdr-patches blocks from ~/.config/herdr/config.toml
  --stock              With --config, apply stock Herdr $TARGET_HERDR_VERSION bindings only
  --cheatsheet         Install config/tui_herdr.json to ~/.local/share/omarchy-cheatsheet/shortcuts/
  --helpers            Install bin/herdr-last-tab to <bin-dir>
  --apply-to <dir>     Apply patches/*.patch to a Herdr $TARGET_HERDR_VERSION checkout via git am --3way
  --force              Override the $TARGET_HERDR_VERSION checkout check for --apply-to
  --dry-run            Show what would run without modifying files
  -h, --help           Show this help
EOF
}

while [[ $# -gt 0 ]]; do
	case "$1" in
	--build)
		DO_BUILD=true
		shift
		;;
	--uninstall)
		DO_UNINSTALL=true
		shift
		;;
	--bin-dir)
		BIN_DIR="${2:?--bin-dir requires a directory}"
		BIN_DIR_EXPLICIT=true
		shift 2
		;;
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

BIN_DIR="$(realpath -m "$BIN_DIR")"

CACHE_ROOT="${XDG_CACHE_HOME:-$HOME/.cache}/ntw-omarchy-herdr-patches"
BUILD_DIR="${HERDR_BUILD_DIR:-$CACHE_ROOT/herdr-$TARGET_HERDR_VERSION}"
STATE_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/ntw-omarchy-herdr-patches"
MARKER_FILE="$STATE_DIR/installed-binary"
CHEATSHEET_MARKER="$STATE_DIR/installed-cheatsheet"
CONFIG_TARGET="${XDG_CONFIG_HOME:-$HOME/.config}/herdr/config.toml"
CHEATSHEET_TARGET="${XDG_DATA_HOME:-$HOME/.local/share}/omarchy-cheatsheet/shortcuts/tui_herdr.json"

if $DO_BUILD && $DO_UNINSTALL; then
	echo "Error: --build and --uninstall cannot be used together." >&2
	exit 2
fi

if $DO_BUILD && $REMOVE_CONFIG; then
	echo "Error: --build and --remove-config cannot be used together." >&2
	exit 2
fi

if $DO_UNINSTALL && ($INSTALL_CONFIG || $INSTALL_CHEATSHEET || $INSTALL_HELPERS || $APPLY_PATCHES); then
	echo "Error: --uninstall cannot be combined with install/apply options." >&2
	exit 2
fi

if $INSTALL_CONFIG && $REMOVE_CONFIG; then
	echo "Error: --config and --remove-config cannot be used together." >&2
	exit 2
fi

if ! $DO_BUILD && ! $DO_UNINSTALL && ! $INSTALL_CONFIG && ! $REMOVE_CONFIG && ! $INSTALL_CHEATSHEET && ! $INSTALL_HELPERS && ! $APPLY_PATCHES; then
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

ensure_cargo() {
	if [[ -d "$HOME/.cargo/bin" ]] && [[ ":$PATH:" != *":$HOME/.cargo/bin:"* ]]; then
		export PATH="$HOME/.cargo/bin:$PATH"
	fi
	if command -v cargo >/dev/null 2>&1; then
		return 0
	fi
	if $DRY_RUN; then
		if command -v omarchy-install-dev-env >/dev/null 2>&1; then
			echo "[dry-run] cargo not found; would prompt to run: omarchy-install-dev-env rust"
		else
			echo "[dry-run] cargo not found; would require Rust (cargo) before building"
		fi
		return 0
	fi
	if command -v omarchy-install-dev-env >/dev/null 2>&1; then
		if [[ -t 0 ]]; then
			local reply=""
			printf 'Rust (cargo) is required to build Herdr %s.\n' "$TARGET_HERDR_VERSION"
			printf 'Install Rust via Omarchy now (omarchy-install-dev-env rust)? [Y/n] '
			read -r reply || true
			case "$reply" in
			"" | [Yy] | [Yy][Ee][Ss])
				omarchy-install-dev-env rust
				if [[ -d "$HOME/.cargo/bin" ]] && [[ ":$PATH:" != *":$HOME/.cargo/bin:"* ]]; then
					export PATH="$HOME/.cargo/bin:$PATH"
				fi
				if command -v cargo >/dev/null 2>&1; then
					return 0
				fi
				echo "Error: omarchy-install-dev-env rust finished, but cargo is still not on PATH." >&2
				exit 1
				;;
			*)
				echo "Aborted. Install Rust via Omarchy Menu -> Install -> Development -> Rust (or 'omarchy-install-dev-env rust') and re-run." >&2
				exit 1
				;;
			esac
		else
			echo "Error: missing required tool for --build: cargo" >&2
			echo "Install Rust via Omarchy Menu -> Install -> Development -> Rust (or run 'omarchy-install-dev-env rust') and re-run." >&2
			exit 1
		fi
	fi
	echo "Error: missing required tool for --build: cargo" >&2
	echo "Install Rust (cargo) via Omarchy Menu -> Install -> Development -> Rust or https://rustup.rs and re-run." >&2
	exit 1
}

check_required_tools() {
	ensure_cargo
	local missing=()
	local tool
	for tool in git python3 jq; do
		if ! command -v "$tool" >/dev/null 2>&1; then
			missing+=("$tool")
		fi
	done
	if [[ ${#missing[@]} -gt 0 ]]; then
		echo "Error: missing required tool(s) for --build: ${missing[*]}" >&2
		echo "Install the missing tool(s) and re-run ./install.sh --build." >&2
		exit 1
	fi
}

do_install_config() {
	local cfg_args=(config --apply --target "$CONFIG_TARGET" --bin-dir "$BIN_DIR")
	if $STOCK_MODE; then
		cfg_args+=(--stock)
	fi
	if $DRY_RUN; then
		cfg_args+=(--dry-run)
	fi
	python3 "$REPO_DIR/scripts/configure-herdr.py" "${cfg_args[@]}"
}

do_remove_config() {
	local cfg_args=(config --remove --target "$CONFIG_TARGET")
	if $DRY_RUN; then
		cfg_args+=(--dry-run)
	fi
	python3 "$REPO_DIR/scripts/configure-herdr.py" "${cfg_args[@]}"
}

do_install_cheatsheet() {
	local cs_args=(cheatsheet --apply --target "$CHEATSHEET_TARGET" --marker "$CHEATSHEET_MARKER")
	if $DRY_RUN; then
		cs_args+=(--dry-run)
	fi
	python3 "$REPO_DIR/scripts/configure-herdr.py" "${cs_args[@]}"
}

do_remove_cheatsheet() {
	local cs_args=(cheatsheet --remove --target "$CHEATSHEET_TARGET" --marker "$CHEATSHEET_MARKER")
	if $DRY_RUN; then
		cs_args+=(--dry-run)
	fi
	python3 "$REPO_DIR/scripts/configure-herdr.py" "${cs_args[@]}"
}

do_install_helpers() {
	run install -Dm755 "$REPO_DIR/bin/herdr-last-tab" "$BIN_DIR/herdr-last-tab"
}

if $DO_BUILD; then
	raw_target_bin="$BIN_DIR/herdr"
	if [[ -L "$raw_target_bin" ]]; then
		echo "Error: refusing to overwrite symlink at $raw_target_bin." >&2
		exit 1
	fi
	if [[ -L "$BIN_DIR/herdr-last-tab" ]]; then
		echo "Error: refusing to overwrite symlink at $BIN_DIR/herdr-last-tab." >&2
		exit 1
	fi
	target_bin="$(realpath -m "$raw_target_bin")"
	if [[ "$target_bin" == "/usr/bin/herdr" ]]; then
		echo "Error: refusing to install patched binary to /usr/bin/herdr (resolved from $BIN_DIR)." >&2
		exit 1
	fi

	check_required_tools

	cat <<EOF
CAUTION: Building a locally patched Herdr ($TARGET_HERDR_VERSION).
Do NOT report issues from this patched build to the upstream Herdr developers.
Always reproduce on unpatched stock Herdr first, or file issues in ntw-omarchy-herdr-patches.

EOF

	patches=("$REPO_DIR"/patches/*.patch)
	if $DRY_RUN; then
		if [[ -d "$BUILD_DIR/.git" ]]; then
			run git -C "$BUILD_DIR" status --porcelain
			run git -C "$BUILD_DIR" fetch --tags origin
		else
			run mkdir -p "$(dirname "$BUILD_DIR")"
			run git clone --branch "$TARGET_HERDR_VERSION" "$HERDR_UPSTREAM_URL" "$BUILD_DIR"
		fi
		run git -C "$BUILD_DIR" checkout --detach "$TARGET_HERDR_VERSION"
		run git -C "$BUILD_DIR" -c user.name="ntw-omarchy-herdr-patches" -c user.email="patches@local" am --3way "${patches[@]}"
		run cargo build --release --manifest-path "$BUILD_DIR/Cargo.toml"
		run install -Dm755 "$BUILD_DIR/target/release/herdr" "$target_bin"
		printf '[dry-run] Would record installed binary %s in %s\n' "$target_bin" "$MARKER_FILE"
	else
		if [[ -d "$BUILD_DIR/.git" ]]; then
			if [[ -d "$BUILD_DIR/.git/rebase-apply" || -d "$BUILD_DIR/.git/rebase-merge" ]]; then
				echo "Refusing to build in $BUILD_DIR: an unfinished git am/rebase is in progress. Clean or remove it first." >&2
				exit 1
			fi
			if [[ -n "$(git -C "$BUILD_DIR" status --porcelain)" ]]; then
				echo "Refusing to build in $BUILD_DIR: working tree has local changes. Commit, clean, or choose an empty HERDR_BUILD_DIR." >&2
				exit 1
			fi
			git -C "$BUILD_DIR" fetch --tags origin
		elif [[ -e "$BUILD_DIR" ]]; then
			echo "Refusing to build in $BUILD_DIR: path exists and is not a git checkout." >&2
			exit 1
		else
			mkdir -p "$(dirname "$BUILD_DIR")"
			git clone --branch "$TARGET_HERDR_VERSION" "$HERDR_UPSTREAM_URL" "$BUILD_DIR"
			printf 'managed-by=ntw-omarchy-herdr-patches\n' >"$BUILD_DIR/.git/.ntw-herdr-managed-build"
		fi
		git -C "$BUILD_DIR" checkout --detach "$TARGET_HERDR_COMMIT"
		actual_commit="$(git -C "$BUILD_DIR" rev-parse --verify HEAD)"
		if [[ "$actual_commit" != "$TARGET_HERDR_COMMIT" ]]; then
			echo "Refusing to build in $BUILD_DIR: expected Herdr commit $TARGET_HERDR_COMMIT, got $actual_commit." >&2
			exit 1
		fi
		git -C "$BUILD_DIR" -c user.name="ntw-omarchy-herdr-patches" -c user.email="patches@local" am --3way "${patches[@]}"
		cargo build --release --manifest-path "$BUILD_DIR/Cargo.toml"
		install -Dm755 "$BUILD_DIR/target/release/herdr" "$target_bin"
	fi

	do_install_helpers
	if ! $DRY_RUN; then
		mkdir -p "$STATE_DIR"
		bin_sha="$(sha256sum "$target_bin" | awk '{print $1}')"
		helper_path="$BIN_DIR/herdr-last-tab"
		helper_sha=""
		if [[ -f "$helper_path" && ! -L "$helper_path" ]]; then
			helper_sha="$(sha256sum "$helper_path" | awk '{print $1}')"
		fi
		{
			printf '%s\n' "$target_bin"
			printf 'bin_sha256=%s\n' "$bin_sha"
			printf 'helper_path=%s\n' "$helper_path"
			printf 'helper_sha256=%s\n' "$helper_sha"
		} >"$MARKER_FILE"
	fi
	do_install_config
	do_install_cheatsheet

	resolved_herdr="$(command -v herdr 2>/dev/null || echo "not found in PATH")"
	cat <<EOF

Build and install summary:
  Target version:   $TARGET_HERDR_VERSION (patched)
  Installed binary: $BIN_DIR/herdr
  Active 'herdr':   $resolved_herdr
  Marker file:      $MARKER_FILE
  Config file:      $CONFIG_TARGET
  Cheatsheet:       $CHEATSHEET_TARGET

Next steps:
  1. Ensure $BIN_DIR is ahead of /usr/bin in your PATH.
  2. Close all Herdr windows and restart the Herdr server:
       herdr server stop
  3. Relaunch Herdr to pick up the patched binary and keybindings.
EOF
	exit 0
fi

if $DO_UNINSTALL; then
	recorded_bin=""
	recorded_bin_sha=""
	recorded_helper_path=""
	recorded_helper_sha=""
	if [[ -f "$MARKER_FILE" && ! -L "$MARKER_FILE" ]]; then
		while IFS= read -r line; do
			line="${line%$'\r'}"
			if [[ -z "$recorded_bin" && "$line" != *=* ]]; then
				recorded_bin="$line"
			elif [[ "$line" == bin_sha256=* ]]; then
				recorded_bin_sha="${line#bin_sha256=}"
			elif [[ "$line" == helper_path=* ]]; then
				recorded_helper_path="${line#helper_path=}"
			elif [[ "$line" == helper_sha256=* ]]; then
				recorded_helper_sha="${line#helper_sha256=}"
			fi
		done <"$MARKER_FILE"
	fi

	if ! $BIN_DIR_EXPLICIT && [[ -n "$recorded_bin" ]]; then
		target_bin="$recorded_bin"
		helper_dir="$(dirname "$recorded_bin")"
	else
		target_bin="$BIN_DIR/herdr"
		helper_dir="$BIN_DIR"
	fi

	remove_marker=false
	if [[ "$target_bin" == "/usr/bin/herdr" ]]; then
		echo "Skipping binary removal: refusing to touch /usr/bin/herdr." >&2
	elif [[ -f "$MARKER_FILE" && ! -L "$MARKER_FILE" ]]; then
		if [[ -n "$recorded_bin" && "$recorded_bin" != "/usr/bin/herdr" && "$recorded_bin" == "$target_bin" ]]; then
			remove_marker=true
			if [[ -L "$target_bin" ]]; then
				echo "Skipping binary removal: refusing to remove symlink at $target_bin." >&2
			elif [[ -f "$target_bin" ]]; then
				if [[ -z "$recorded_bin_sha" ]]; then
					echo "Skipping binary removal: missing SHA-256 digest in $MARKER_FILE (preserving $target_bin)." >&2
				elif [[ "$(sha256sum "$target_bin" | awk '{print $1}')" != "$recorded_bin_sha" ]]; then
					echo "Skipping binary removal: $target_bin was modified after install." >&2
				else
					run rm -f "$target_bin"
					if ! $DRY_RUN; then
						echo "Removed patched binary: $target_bin"
					fi
				fi
			else
				echo "Patched binary already absent: $target_bin"
			fi
		else
			echo "Skipping binary removal: $target_bin does not match marker ($MARKER_FILE)."
		fi
	else
		if $DRY_RUN; then
			printf '[dry-run] Would remove %s if recorded in %s (never touches /usr/bin/herdr)\n' "$target_bin" "$MARKER_FILE"
		else
			echo "Skipping binary removal: no marker file at $MARKER_FILE (leaving $target_bin untouched)."
		fi
	fi

	if [[ "$helper_dir" == "/usr/bin" ]]; then
		echo "Skipping helper removal: refusing to touch /usr/bin." >&2
	else
		helper_path="${recorded_helper_path:-$helper_dir/herdr-last-tab}"
		if [[ "$helper_path" == "/usr/bin/"* ]]; then
			echo "Skipping helper removal: refusing to touch /usr/bin." >&2
		elif $DRY_RUN; then
			run rm -f "$helper_path"
		elif [[ -L "$helper_path" ]]; then
			echo "Skipping helper removal: refusing to remove symlink at $helper_path." >&2
		elif [[ -f "$helper_path" ]]; then
			if [[ -z "$recorded_helper_sha" ]]; then
				echo "Skipping helper removal: missing SHA-256 digest in $MARKER_FILE (preserving $helper_path)." >&2
			elif [[ "$(sha256sum "$helper_path" | awk '{print $1}')" != "$recorded_helper_sha" ]]; then
				echo "Skipping helper removal: $helper_path was modified after install." >&2
			else
				rm -f "$helper_path"
				echo "Removed $helper_path"
			fi
		else
			echo "Helper already absent: $helper_path"
		fi
	fi

	do_remove_config
	do_remove_cheatsheet

	if $DRY_RUN; then
		run rm -rf "$BUILD_DIR"
		if $remove_marker; then
			run rm -f "$MARKER_FILE"
		fi
	else
		if [[ -d "$BUILD_DIR" ]]; then
			if [[ -n "${HERDR_BUILD_DIR:-}" ]]; then
				echo "Preserving custom HERDR_BUILD_DIR: $BUILD_DIR"
			elif [[ -L "$BUILD_DIR" || ! -f "$BUILD_DIR/.git/.ntw-herdr-managed-build" ]]; then
				echo "Preserving unverified build directory: $BUILD_DIR"
			elif [[ -d "$BUILD_DIR/.git" && -n "$(git -C "$BUILD_DIR" status --porcelain)" ]]; then
				echo "Preserving dirty build cache: $BUILD_DIR"
			else
				rm -rf "$BUILD_DIR"
				echo "Removed build cache: $BUILD_DIR"
			fi
		fi
		if [[ -d "$CACHE_ROOT" ]]; then
			rmdir "$CACHE_ROOT" 2>/dev/null || true
		fi
		if $remove_marker && [[ -e "$MARKER_FILE" || -L "$MARKER_FILE" ]]; then
			rm -f "$MARKER_FILE"
			echo "Removed marker file: $MARKER_FILE"
		fi
		if [[ -d "$STATE_DIR" ]]; then
			rmdir "$STATE_DIR" 2>/dev/null || true
		fi
	fi

	resolved_herdr="$(command -v herdr 2>/dev/null || echo "/usr/bin/herdr (not in PATH)")"
	cat <<EOF

Uninstall summary:
  Active 'herdr': $resolved_herdr
  Stock /usr/bin/herdr is untouched and active again.
  Close Herdr windows and run 'herdr server stop' if a patched server is still running.
EOF
	exit 0
fi

if $INSTALL_CONFIG; then
	do_install_config
fi

if $REMOVE_CONFIG; then
	do_remove_config
fi

if $INSTALL_CHEATSHEET; then
	do_install_cheatsheet
fi

if $INSTALL_HELPERS; then
	do_install_helpers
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
	run git -C "$HERDR_REPO" -c user.name="ntw-omarchy-herdr-patches" -c user.email="patches@local" am --3way "${patches[@]}"
fi
