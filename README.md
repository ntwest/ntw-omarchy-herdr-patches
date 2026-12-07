# omarchy-herdr-patches

> [!CAUTION]
> **If you install these patches, DO NOT bug the upstream Herdr developers if you have issues.** Always reproduce your problem completely on full, unpatched stock Herdr before contacting them—otherwise file an issue here instead.

Keyboard-control patches, helper scripts, and a `Ctrl + Space` / `Ctrl + Alt` keybinding profile for [Herdr](https://github.com/herdrdev/herdr) on Omarchy, designed to pair with [omarchy-cheatsheet](https://github.com/ntwest/omarchy-cheatsheet).

## What is included

- `patches/` — five `git format-patch` commits:
  1. `0001-fix-support-home-and-page-keys-in-keybindings.patch` — adds `home`, `end`, `pageup`, `pagedown` keybinding parsing.
  2. `0002-fix-keep-a-moved-focused-workspace-visible-in-the-si.patch` — keeps a moved focused workspace scrolled into view in the sidebar.
  3. `0003-feat-add-10-step-workspace-jump-and-reorder-keybindi.patch` — adds `previous_workspace_10`, `next_workspace_10`, `move_workspace_up_10`, and `move_workspace_down_10`.
  4. `0004-feat-expose-client-selected-pane-lookup.patch` — exposes per-client selected pane lookup over the Herdr socket API.
  5. `0005-feat-guard-pane-input-with-client-selection.patch` — guards pane input with client selection across multi-window setups.
- `bin/` — shell command helpers (`jq` + `socat` required):
  - `bin/herdr-last-tab` — focuses the final tab in the active workspace (`Ctrl + Alt + 0`).
  - `bin/herdr-workspace-shift` — moves the active workspace up or down one slot without wrapping (`Ctrl + Alt + Shift + PgUp/PgDn`).
- `config/config.toml` — keyboard-first `[keys]` section pairing `Ctrl + Space` prefix chords with direct `Ctrl + Alt` chords.

## Install helper scripts

```bash
./install.sh --helpers
```

## Apply patches to a Herdr checkout

```bash
./install.sh --apply-to /path/to/herdr
```

Then build from that Herdr checkout:

```bash
cargo build --release
```

Install the built binary alongside `/usr/bin/herdr` (for example `/usr/local/bin/herdr`) and set `CHEATSHEET_HERDR_BIN=/usr/local/bin/herdr` if using `cheatsheet-herdr`.
