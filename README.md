# ntw-omarchy-herdr-patches

> [!CAUTION]
> **If you install these patches, DO NOT bug the upstream Herdr developers if you have issues.** Always reproduce your problem completely on full, unpatched stock Herdr before contacting them—otherwise file an issue here instead.

Keyboard-first configuration, optional shell helpers, and optional source patches for [Herdr](https://github.com/herdrdev/herdr) on Omarchy, aligned with `ntw.cheatsheet` ([omarchy-cheatsheet](https://github.com/ntwest/omarchy-cheatsheet)).

## Target version

This repository targets **Herdr `v0.9.5`** (recorded in `HERDR_VERSION`).

- Most of `config/config.toml` and `bin/herdr-last-tab` work on stock Herdr `v0.9.5`.
- The five patches in `patches/` apply cleanly on top of Herdr tag `v0.9.5`.

## Quick start: build and install everything

To clone Herdr `v0.9.5`, apply all patches, compile a release binary into `~/.local/bin/herdr` (leaving stock `/usr/bin/herdr` untouched), and install the helpers, keybindings, and cheatsheet override in one step:

```bash
# Preview every step first
./install.sh --build --dry-run

# Build and install (requires git, cargo, python3, jq, socat)
./install.sh --build

# Or install binaries and helpers to a custom directory
./install.sh --build --bin-dir /path/to/bin
```

After `--build` completes, close open Herdr windows and stop the running server (`herdr server stop`) so relaunching Herdr picks up the patched binary.

### Uninstall and return to stock Herdr

```bash
# Preview removal
./install.sh --uninstall --dry-run

# Remove patched binary, helpers, managed config blocks, cheatsheet override, and build cache
./install.sh --uninstall
```

Without `--bin-dir`, `--uninstall` reads the recorded binary path from `${XDG_DATA_HOME:-~/.local/share}/ntw-omarchy-herdr-patches/installed-binary` (and removes helpers from its directory). With an explicit `--bin-dir`, it removes `<bin-dir>/herdr` and clears the marker only if the canonical path matches the marker. It never touches `/usr/bin/herdr` (even via `/bin`), preserves unrelated files in `${XDG_DATA_HOME:-~/.local/share}/ntw-omarchy-herdr-patches/` (such as a cloned `repo/`), preserves user-authored `tui_herdr.json` overrides, and keeps unrelated sections in `~/.config/herdr/config.toml`.

## 1. Declarative configuration

Start here. Pair these files with `~/.config/hypr/cheatsheet-keyboard.lua` (which moves desktop chords onto `SUPER` when **Apply Layered Chord Rebinds** / `rebinds --apply` is enabled) so `Ctrl + Space` (prefix) and `Ctrl + Alt` (direct) belong cleanly to Herdr.

### Herdr keybindings (`config/config.toml`)

Apply the key profile non-destructively with `./install.sh --config` (it backs up any existing `~/.config/herdr/config.toml`, preserves unrelated sections and custom keys, and validates the resulting TOML before writing):

```bash
# Full profile (for patched Herdr v0.9.5)
./install.sh --config

# Stock Herdr v0.9.5 profile (omits pageup/pagedown/home/end and *_10 bindings)
./install.sh --config --stock

# Preview without modifying files
./install.sh --config --dry-run

# Remove the managed blocks and restore shadowed keys
./install.sh --remove-config
```

You can also run `scripts/configure-herdr.py` directly (supports `config --apply`, `config --remove`, `config --check`, `--stock`, `--bin-dir DIR`, `--target PATH`, `--dry-run`, plus `cheatsheet --apply` and `cheatsheet --remove`), or merge `config/config.toml` into `~/.config/herdr/config.toml` by hand. The file is divided into three sections:

1. **Works on stock Herdr `v0.9.5`** — prefix chords, direct `Ctrl + Alt` pane/tab/workspace bindings, and `resize_pane_* = ""` unbinds so `swap_pane_*` can use `Ctrl + Alt + Shift + Arrows`.
2. **Requires patches `0001`–`0003` on Herdr `v0.9.5`** — `home`/`end`/`pageup`/`pagedown` chords and 10-step workspace jump/reorder (`previous_workspace_10`, `next_workspace_10`, `move_workspace_up_10`, `move_workspace_down_10`). On stock Herdr `v0.9.5`, keep `previous_workspace = "prefix+shift+p"` / `next_workspace = "prefix+shift+n"` and omit the `*_10` entries.
3. **Optional `[[keys.command]]` helpers** — `herdr-last-tab` (`Ctrl + Alt + 0`) and `herdr-workspace-shift` (`Ctrl + Alt + Shift + PgUp/PgDn`).

### Cheatsheet override (`config/tui_herdr.json`)

Install `config/tui_herdr.json` so `ntw.cheatsheet` displays your custom Herdr keybindings instead of the bundled defaults (backs up any existing override first):

```bash
./install.sh --cheatsheet
```

Or copy it manually:

```bash
install -Dm644 config/tui_herdr.json ~/.local/share/omarchy-cheatsheet/shortcuts/tui_herdr.json
```

## 2. Optional command helpers

The scripts in `bin/` require `jq` and `socat`:

- `bin/herdr-last-tab` — focuses the final tab in the active workspace (`Ctrl + Alt + 0`). Works on stock Herdr `v0.9.5`.
- `bin/herdr-workspace-shift` — moves the active workspace up or down one slot without wrapping (`Ctrl + Alt + Shift + PgUp/PgDn`; the `PgUp`/`PgDn` keybinding requires patch `0001`, or rebind it on stock Herdr).

Install them with plain `install` (or `cp`):

```bash
install -Dm755 bin/herdr-last-tab ~/.local/bin/herdr-last-tab
install -Dm755 bin/herdr-workspace-shift ~/.local/bin/herdr-workspace-shift
```

Or use the convenience script:

```bash
./install.sh --helpers
```

## 3. Optional patches for Herdr `v0.9.5`

`patches/` contains five `git format-patch` commits pinned to Herdr `v0.9.5`:

1. `0001-fix-support-home-and-page-keys-in-keybindings.patch` — adds `home`, `end`, `pageup`, and `pagedown` keybinding parsing.
2. `0002-fix-keep-a-moved-focused-workspace-visible-in-the-si.patch` — keeps a moved focused workspace scrolled into view in the sidebar.
3. `0003-feat-add-10-step-workspace-jump-and-reorder-keybindi.patch` — adds `previous_workspace_10`, `next_workspace_10`, `move_workspace_up_10`, and `move_workspace_down_10`.
4. `0004-feat-expose-client-selected-pane-lookup.patch` — exposes per-client selected pane lookup over the Herdr socket API.
5. `0005-feat-guard-pane-input-with-client-selection.patch` — guards pane input with client selection across multi-window setups.

Check out `v0.9.5` in your Herdr repository and apply the patches:

```bash
git -C /path/to/herdr checkout v0.9.5
git -C /path/to/herdr am --3way /path/to/ntw-omarchy-herdr-patches/patches/*.patch
```

Or use `./install.sh --apply-to` (which verifies the checkout is at `v0.9.5` unless `--force` is passed):

```bash
./install.sh --apply-to /path/to/herdr
```

Build the patched binary:

```bash
cargo build --release --manifest-path /path/to/herdr/Cargo.toml
```

Install the built binary to `~/.local/bin/herdr` (or `/usr/local/bin/herdr`), verify the version, and restart the Herdr server so the new binary takes effect:

```bash
install -Dm755 /path/to/herdr/target/release/herdr ~/.local/bin/herdr
herdr --version
```

If you install to `/usr/local/bin/herdr` and use `cheatsheet-herdr`, set `CHEATSHEET_HERDR_BIN=/usr/local/bin/herdr`. Restart the running Herdr server after upgrading the binary.
