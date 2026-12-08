# ntw-omarchy-herdr-patches

> [!CAUTION]
> **If you install these patches, DO NOT bug the upstream Herdr developers if you have issues.** Always reproduce your problem completely on full, unpatched stock Herdr before contacting them. Otherwise, file an issue here instead.

This repository provides keyboard-first configuration, optional shell helpers, and optional source patches for [Herdr](https://github.com/herdrdev/herdr) on Omarchy, aligned with `ntw.cheatsheet` in [omarchy-cheatsheet](https://github.com/ntwest/omarchy-cheatsheet).

## Target version

This repository targets **Herdr `v0.9.5`**, recorded in `HERDR_VERSION`.

- Most of `config/config.toml` and `bin/herdr-last-tab` work on stock Herdr `v0.9.5`.
- All five patches in `patches/` apply cleanly on top of Herdr tag `v0.9.5`.

## Quick start: build and install everything

Run `./install.sh --build` to clone Herdr `v0.9.5`, apply all five patches, compile a release binary into `~/.local/bin/herdr`, and install the helper, keybindings, and cheatsheet override in one step. Stock `/usr/bin/herdr` stays untouched. Building requires `git`, `cargo`, `python3`, and `jq`.

```bash
# Preview every step first
./install.sh --build --dry-run

# Build and install (requires git, cargo, python3, jq)
./install.sh --build

# Or install binaries and helpers to a custom directory
./install.sh --build --bin-dir /path/to/bin
```

After `--build` completes, close open Herdr windows and run `herdr server stop` so relaunching Herdr picks up the patched binary.

### Uninstall and return to stock Herdr

Run `./install.sh --uninstall` to remove the patched binary, helpers, managed config blocks, cheatsheet override, and build cache.

```bash
# Preview removal
./install.sh --uninstall --dry-run

# Remove patched binary, helpers, managed config blocks, cheatsheet override, and build cache
./install.sh --uninstall
```

Uninstall rules:

- Without `--bin-dir`, `--uninstall` reads the recorded binary path from `${XDG_DATA_HOME:-~/.local/share}/ntw-omarchy-herdr-patches/installed-binary` and removes helpers from that directory.
- With an explicit `--bin-dir`, it removes `<bin-dir>/herdr` and clears the marker only if the canonical path matches the marker.
- It never touches `/usr/bin/herdr`, even through `/bin`.
- It preserves unrelated files in `${XDG_DATA_HOME:-~/.local/share}/ntw-omarchy-herdr-patches/` such as a cloned `repo/`, preserves user-authored `tui_herdr.json` overrides, and keeps unrelated sections in `~/.config/herdr/config.toml`.

## 1. Declarative configuration

Start with these config files. Pair them with `~/.config/hypr/cheatsheet-keyboard.lua`, which moves desktop chords onto `SUPER` when **Apply Layered Chord Rebinds** or `rebinds --apply` is enabled. That leaves `Ctrl + Space` for prefix chords and `Ctrl + Alt` for direct Herdr bindings.

### Herdr keybindings (`config/config.toml`)

Run `./install.sh --config` to apply the key profile non-destructively. It backs up any existing `~/.config/herdr/config.toml`, preserves unrelated sections and custom keys, and validates the resulting TOML before writing.

```bash
# Full profile (for patched Herdr v0.9.5)
./install.sh --config

# Stock Herdr v0.9.5 profile (omits pageup/pagedown/home/end and [[keys.workspace_jump]] bindings)
./install.sh --config --stock

# Preview without modifying files
./install.sh --config --dry-run

# Remove the managed blocks and restore shadowed keys
./install.sh --remove-config
```

You can also run `scripts/configure-herdr.py` directly, or merge `config/config.toml` into `~/.config/herdr/config.toml` by hand. `scripts/configure-herdr.py` supports `config --apply`, `config --remove`, `config --check`, `--stock`, `--bin-dir DIR`, `--target PATH`, `--dry-run`, `cheatsheet --apply`, and `cheatsheet --remove`.

`config/config.toml` has three sections:

1. **Works on stock Herdr `v0.9.5`:** Prefix chords, direct `Ctrl + Alt` pane, tab, and workspace bindings, and `resize_pane_* = ""` unbinds so `swap_pane_*` can use `Ctrl + Alt + Shift + Arrows`.
2. **Requires patches `0001`–`0003` on Herdr `v0.9.5`:** `home`, `end`, `pageup`, and `pagedown` chords plus repeatable `[[keys.workspace_jump]]` entries (default 5-step focus jump on `Ctrl + Alt + Home/End`, 5-step reorder on `Ctrl + Alt + Shift + Home/End`, and 1-step reorder on `Ctrl + Alt + Shift + PgUp/PgDn`). On stock Herdr `v0.9.5`, keep `previous_workspace = "prefix+shift+p"` and `next_workspace = "prefix+shift+n"`, and omit the `[[keys.workspace_jump]]` blocks.
3. **Optional `[[keys.command]]` helper:** `herdr-last-tab` on `Ctrl + Alt + 0`.

### Cheatsheet override (`config/tui_herdr.json`)

Run `./install.sh --cheatsheet` to install `config/tui_herdr.json` so `ntw.cheatsheet` displays your custom Herdr keybindings instead of the bundled defaults. It backs up any existing override first.

```bash
./install.sh --cheatsheet
```

Or copy the file manually:

```bash
install -Dm644 config/tui_herdr.json ~/.local/share/omarchy-cheatsheet/shortcuts/tui_herdr.json
```

## 2. Optional command helper

The script in `bin/` requires `jq`:

- `bin/herdr-last-tab`: Focuses the final tab in the active workspace on `Ctrl + Alt + 0`. Works on stock Herdr `v0.9.5`.

Install it with `install` or `cp`:

```bash
install -Dm755 bin/herdr-last-tab ~/.local/bin/herdr-last-tab
```

Or run the convenience script:

```bash
./install.sh --helpers
```

## 3. Optional patches for Herdr `v0.9.5`

`patches/` contains five `git format-patch` commits pinned to Herdr `v0.9.5`:

1. `0001-fix-support-home-and-page-keys-in-keybindings.patch`: Adds `home`, `end`, `pageup`, and `pagedown` keybinding parsing.
2. `0002-fix-keep-a-moved-focused-workspace-visible-in-the-si.patch`: Keeps a moved focused workspace scrolled into view in the sidebar.
3. `0003-feat-add-configurable-workspace-jump-bindings.patch`: Adds repeatable `[[keys.workspace_jump]]` bindings (`key`, `direction`, `step`, `mode`) for multi-step workspace jumping and reordering.
4. `0004-feat-expose-client-selected-pane-lookup.patch`: Exposes per-client selected pane lookup over the Herdr socket API.
5. `0005-feat-guard-pane-input-with-client-selection.patch`: Guards pane input with client selection across multi-window setups.

Check out `v0.9.5` in your Herdr repository and apply the patches:

```bash
git -C /path/to/herdr checkout v0.9.5
git -C /path/to/herdr am --3way /path/to/ntw-omarchy-herdr-patches/patches/*.patch
```

Or use `./install.sh --apply-to`, which verifies the checkout is at `v0.9.5` unless `--force` is passed:

```bash
./install.sh --apply-to /path/to/herdr
```

Build the patched binary:

```bash
cargo build --release --manifest-path /path/to/herdr/Cargo.toml
```

Install the built binary to `~/.local/bin/herdr` or `/usr/local/bin/herdr`, verify the version, and restart the Herdr server so the new binary takes effect:

```bash
install -Dm755 /path/to/herdr/target/release/herdr ~/.local/bin/herdr
herdr --version
```

If you install to `/usr/local/bin/herdr` and use `cheatsheet-herdr`, set `CHEATSHEET_HERDR_BIN=/usr/local/bin/herdr`. Restart the running Herdr server after upgrading the binary.
