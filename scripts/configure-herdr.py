#!/usr/bin/env python3
"""Safe, non-destructive configurator for Herdr and omarchy-cheatsheet."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import tomllib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parent.parent
SOURCE_CONFIG = REPO_DIR / "config" / "config.toml"
SOURCE_CHEATSHEET = REPO_DIR / "config" / "tui_herdr.json"

DEFAULT_CONFIG_TARGET = Path.home() / ".config" / "herdr" / "config.toml"
DEFAULT_CHEATSHEET_TARGET = (
    Path.home()
    / ".local"
    / "share"
    / "omarchy-cheatsheet"
    / "shortcuts"
    / "tui_herdr.json"
)

KEYS_BEGIN = (
    "# >>> ntw-omarchy-herdr-patches keys (managed; do not edit inside markers)"
)
KEYS_END = "# <<< ntw-omarchy-herdr-patches keys"
WORKSPACE_JUMPS_BEGIN = "# >>> ntw-omarchy-herdr-patches workspace_jumps (managed; do not edit inside markers)"
WORKSPACE_JUMPS_END = "# <<< ntw-omarchy-herdr-patches workspace_jumps"
COMMANDS_BEGIN = (
    "# >>> ntw-omarchy-herdr-patches commands (managed; do not edit inside markers)"
)
COMMANDS_END = "# <<< ntw-omarchy-herdr-patches commands"
MANAGED_BEGIN_PREFIX = "# >>> ntw-omarchy-herdr-patches"
MANAGED_END_PREFIX = "# <<< ntw-omarchy-herdr-patches"
SHADOWED_PREFIX = "# [ntw-omarchy-herdr-patches shadowed] "

PATCHED_KEY_TOKENS = frozenset({"home", "end", "pageup", "pagedown"})

TABLE_HEADER_RE = re.compile(r"^\s*(\[\[?)([^\[\]]+?)(\]\]?)\s*(?:#.*)?$")
ASSIGNMENT_RE = re.compile(r"^(\s*)([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)\s*=")


def _chord_requires_patches(chord: str) -> bool:
    tokens = [part.strip().lower() for part in chord.split("+")]
    return any(tok in PATCHED_KEY_TOKENS for tok in tokens)


def _resolve_helper_prefix(bin_dir: str | Path | None) -> str:
    """Return the helper path prefix, keeping ~/.local/bin when bin_dir is the default."""
    if bin_dir is None:
        return "~/.local/bin"
    default_dir = (Path.home() / ".local" / "bin").resolve(strict=False)
    resolved = Path(bin_dir).expanduser().resolve(strict=False)
    if resolved == default_dir:
        return "~/.local/bin"
    resolved_str = str(resolved).rstrip("/")
    return resolved_str


def load_profile(
    stock: bool = False,
    bin_dir: str | Path | None = None,
) -> tuple[
    dict[str, int | str | list[str]],
    list[dict[str, str | int]],
    list[dict[str, str]],
]:
    """Load key bindings, [[keys.workspace_jump]], and [[keys.command]] from config/config.toml."""
    raw = SOURCE_CONFIG.read_text(encoding="utf-8")
    data = tomllib.loads(raw)
    keys_table: dict[str, Any] = data.get("keys", {})
    helper_prefix = _resolve_helper_prefix(bin_dir)

    bindings: dict[str, int | str | list[str]] = {}
    workspace_jumps: list[dict[str, str | int]] = []
    commands: list[dict[str, str]] = []

    for key, value in keys_table.items():
        if key == "workspace_jump":
            if stock:
                continue
            for entry in value:
                if not isinstance(entry, dict):
                    continue
                normalized_jump: dict[str, str | int] = {}
                for field, field_val in entry.items():
                    if isinstance(field_val, int) and not isinstance(field_val, bool):
                        normalized_jump[field] = field_val
                    else:
                        normalized_jump[field] = str(field_val)
                workspace_jumps.append(normalized_jump)
            continue

        if key == "command":
            for entry in value:
                if not isinstance(entry, dict):
                    continue
                entry_key = str(entry.get("key", ""))
                if stock and _chord_requires_patches(entry_key):
                    continue
                normalized = {k: str(v) for k, v in entry.items()}
                cmd_val = normalized.get("command", "")
                if cmd_val.startswith("~/.local/bin/"):
                    suffix = cmd_val[len("~/.local/bin/") :]
                    normalized["command"] = (
                        f"{helper_prefix}/{suffix}" if helper_prefix else f"/{suffix}"
                    )
                commands.append(normalized)
            continue

        if isinstance(value, int) and not isinstance(value, bool):
            bindings[key] = value
        elif isinstance(value, str):
            if stock and _chord_requires_patches(value):
                continue
            bindings[key] = value
        elif isinstance(value, list):
            chords = [str(item) for item in value]
            if stock:
                chords = [c for c in chords if not _chord_requires_patches(c)]
                if not chords:
                    continue
                bindings[key] = chords[0] if len(chords) == 1 else chords
            else:
                bindings[key] = chords

    return bindings, workspace_jumps, commands


def _format_toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _format_toml_value(value: int | str | list[str]) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        return _format_toml_string(value)
    return "[" + ", ".join(_format_toml_string(item) for item in value) + "]"


def render_keys_block(bindings: dict[str, int | str | list[str]]) -> list[str]:
    lines = [KEYS_BEGIN]
    for key, value in bindings.items():
        lines.append(f"{key} = {_format_toml_value(value)}")
    lines.append(KEYS_END)
    return lines


def render_workspace_jumps_block(
    workspace_jumps: list[dict[str, str | int]],
) -> list[str]:
    if not workspace_jumps:
        return []
    lines = [WORKSPACE_JUMPS_BEGIN]
    for idx, entry in enumerate(workspace_jumps):
        if idx > 0:
            lines.append("")
        lines.append("[[keys.workspace_jump]]")
        for field in ("key", "direction", "step", "mode"):
            if field in entry:
                lines.append(f"{field} = {_format_toml_value(entry[field])}")
        for field, value in entry.items():
            if field not in ("key", "direction", "step", "mode"):
                lines.append(f"{field} = {_format_toml_value(value)}")
    lines.append(WORKSPACE_JUMPS_END)
    return lines


def render_commands_block(commands: list[dict[str, str]]) -> list[str]:
    if not commands:
        return []
    lines = [COMMANDS_BEGIN]
    for idx, entry in enumerate(commands):
        if idx > 0:
            lines.append("")
        lines.append("[[keys.command]]")
        for field in ("key", "type", "command"):
            if field in entry:
                lines.append(f"{field} = {_format_toml_string(entry[field])}")
        for field, value in entry.items():
            if field not in ("key", "type", "command"):
                lines.append(f"{field} = {_format_toml_string(value)}")
    lines.append(COMMANDS_END)
    return lines


def strip_managed_blocks(text: str) -> tuple[str, bool]:
    """Remove all managed ntw-omarchy-herdr-patches blocks from text."""
    lines = text.splitlines()
    out: list[str] = []
    inside = False
    removed = False

    for line in lines:
        stripped = line.strip()
        if not inside and stripped.startswith(MANAGED_BEGIN_PREFIX):
            inside = True
            removed = True
            continue
        if inside:
            if stripped.startswith(MANAGED_END_PREFIX):
                inside = False
            continue
        out.append(line)

    if inside:
        raise ValueError(
            "Unclosed ntw-omarchy-herdr-patches managed block in target file"
        )

    result = _collapse_trailing_and_extra_blanks(out)
    return result, removed


def _collapse_trailing_and_extra_blanks(lines: list[str]) -> str:
    """Collapse runs of 3+ blank lines to 1 blank line and trim leading/trailing blank lines."""
    cleaned: list[str] = []
    blank_run = 0
    for line in lines:
        if line.strip() == "":
            blank_run += 1
            if blank_run <= 1:
                cleaned.append("")
        else:
            blank_run = 0
            cleaned.append(line)

    while cleaned and cleaned[0].strip() == "":
        cleaned.pop(0)
    while cleaned and cleaned[-1].strip() == "":
        cleaned.pop()

    if not cleaned:
        return ""
    return "\n".join(cleaned) + "\n"


def _scan_toml_line_state(
    line: str,
    multiline_delim: str | None,
    bracket_depth: int,
) -> tuple[str | None, int]:
    """Advance simple TOML multiline-string and bracket state across one line."""
    i = 0
    n = len(line)
    in_single = False
    in_double = False

    while i < n:
        if multiline_delim is not None:
            if multiline_delim == '"""' and line[i] == "\\":
                i += 2
                continue
            if line.startswith(multiline_delim, i):
                multiline_delim = None
                i += 3
                continue
            i += 1
            continue

        ch = line[i]
        if in_double:
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                in_double = False
            i += 1
            continue
        if in_single:
            if ch == "'":
                in_single = False
            i += 1
            continue

        if ch == "#":
            break
        if line.startswith('"""', i):
            multiline_delim = '"""'
            i += 3
            continue
        if line.startswith("'''", i):
            multiline_delim = "'''"
            i += 3
            continue
        if ch == '"':
            in_double = True
            i += 1
            continue
        if ch == "'":
            in_single = True
            i += 1
            continue
        if ch in "[{":
            bracket_depth += 1
        elif ch in "]}":
            bracket_depth = max(0, bracket_depth - 1)
        i += 1

    return multiline_delim, bracket_depth


def _parse_table_header(line: str) -> tuple[str, bool] | None:
    """Return (table_name, is_array_of_tables) if line is a TOML table header."""
    match = TABLE_HEADER_RE.match(line)
    if not match:
        return None
    opener, name, closer = match.groups()
    if len(opener) != len(closer):
        return None
    normalized = ".".join(part.strip() for part in name.split("."))
    return normalized, len(opener) == 2


def _find_keys_table_span(lines: list[str]) -> tuple[int, int] | None:
    """Find (header_index, end_index_exclusive) of the [keys] table, if present."""
    multiline_delim: str | None = None
    bracket_depth = 0
    keys_start: int | None = None

    for idx, line in enumerate(lines):
        if multiline_delim is None and bracket_depth == 0:
            header = _parse_table_header(line)
            if header is not None:
                name, is_array = header
                if keys_start is not None:
                    return keys_start, idx
                if name == "keys" and not is_array:
                    keys_start = idx
        multiline_delim, bracket_depth = _scan_toml_line_state(
            line, multiline_delim, bracket_depth
        )

    if keys_start is not None:
        return keys_start, len(lines)
    return None


def _shadow_overlapping_keys(
    section_lines: list[str], managed_keys: set[str]
) -> list[str]:
    """Comment out assignments in [keys] whose key name is in managed_keys."""
    out: list[str] = []
    multiline_delim: str | None = None
    bracket_depth = 0
    shadowing_continuation = False

    for line in section_lines:
        if shadowing_continuation:
            out.append(f"{SHADOWED_PREFIX}{line}")
            multiline_delim, bracket_depth = _scan_toml_line_state(
                line, multiline_delim, bracket_depth
            )
            if multiline_delim is None and bracket_depth == 0:
                shadowing_continuation = False
            continue

        if multiline_delim is None and bracket_depth == 0:
            match = ASSIGNMENT_RE.match(line)
            if match:
                key_name = match.group(2)
                if key_name in managed_keys:
                    out.append(f"{SHADOWED_PREFIX}{line}")
                    multiline_delim, bracket_depth = _scan_toml_line_state(
                        line, multiline_delim, bracket_depth
                    )
                    if multiline_delim is not None or bracket_depth > 0:
                        shadowing_continuation = True
                    continue

        out.append(line)
        multiline_delim, bracket_depth = _scan_toml_line_state(
            line, multiline_delim, bracket_depth
        )

    return out


def _find_shadowed_groups(lines: list[str]) -> list[tuple[int, int]]:
    """Group shadowed lines into logical TOML assignment spans."""
    groups: list[tuple[int, int]] = []
    idx = 0
    total = len(lines)
    while idx < total:
        if not lines[idx].startswith(SHADOWED_PREFIX):
            idx += 1
            continue
        start = idx
        unshadowed = lines[idx][len(SHADOWED_PREFIX) :]
        multiline_delim, bracket_depth = _scan_toml_line_state(unshadowed, None, 0)
        idx += 1
        while (
            (multiline_delim is not None or bracket_depth > 0)
            and idx < total
            and lines[idx].startswith(SHADOWED_PREFIX)
        ):
            unshadowed = lines[idx][len(SHADOWED_PREFIX) :]
            multiline_delim, bracket_depth = _scan_toml_line_state(
                unshadowed, multiline_delim, bracket_depth
            )
            idx += 1
        groups.append((start, idx))
    return groups


def _unshadow_keys_individually(text: str) -> tuple[str, bool]:
    """Restore shadowed assignment groups individually, keeping any conflicting group shadowed."""
    lines = text.splitlines()
    groups = _find_shadowed_groups(lines)
    if not groups:
        return text, False

    current = list(lines)
    unshadowed_any = False
    for start, end in groups:
        candidate = list(current)
        for pos in range(start, end):
            candidate[pos] = candidate[pos][len(SHADOWED_PREFIX) :]
        try:
            tomllib.loads("\n".join(candidate))
        except tomllib.TOMLDecodeError:
            continue
        current = candidate
        unshadowed_any = True

    if not unshadowed_any:
        return text, False
    return _collapse_trailing_and_extra_blanks(current), True


def _remove_empty_keys_table(text: str) -> str:
    """Remove an empty [keys] header if it has no remaining keys or comments."""
    lines = text.splitlines()
    span = _find_keys_table_span(lines)
    if span is None:
        return text
    start, end = span
    body = lines[start + 1 : end]
    if all(line.strip() == "" for line in body):
        remaining = lines[:start] + lines[end:]
        return _collapse_trailing_and_extra_blanks(remaining)
    return text


def _extract_existing_workspace_jumps(parsed: dict[str, Any]) -> set[str]:
    """Extract normalized keys from parsed [[keys.workspace_jump]]."""
    existing_keys = parsed.get("keys", {})
    existing_jumps = (
        existing_keys.get("workspace_jump", [])
        if isinstance(existing_keys, dict)
        else []
    )
    if not isinstance(existing_jumps, list):
        existing_jumps = []

    seen_keys: set[str] = set()
    for entry in existing_jumps:
        if not isinstance(entry, dict):
            continue
        k = str(entry.get("key", "")).strip().lower()
        if k:
            seen_keys.add(k)
    return seen_keys


def _filter_duplicate_workspace_jumps(
    existing_parsed: dict[str, Any],
    workspace_jumps: list[dict[str, str | int]],
) -> list[dict[str, str | int]]:
    """Skip managed [[keys.workspace_jump]] entries whose key collides with user entries."""
    seen_keys = _extract_existing_workspace_jumps(existing_parsed)
    return [
        entry
        for entry in workspace_jumps
        if str(entry.get("key", "")).strip().lower() not in seen_keys
    ]


def _extract_existing_commands(
    parsed: dict[str, Any],
) -> tuple[set[str], set[tuple[str, str]]]:
    """Extract normalized keys and (type, command) pairs from parsed [[keys.command]]."""
    existing_keys = parsed.get("keys", {})
    existing_cmds = (
        existing_keys.get("command", []) if isinstance(existing_keys, dict) else []
    )
    if not isinstance(existing_cmds, list):
        existing_cmds = []

    seen_keys: set[str] = set()
    seen_commands: set[tuple[str, str]] = set()
    for entry in existing_cmds:
        if not isinstance(entry, dict):
            continue
        k = str(entry.get("key", "")).strip().lower()
        if k:
            seen_keys.add(k)
        t = str(entry.get("type", "")).strip()
        c = str(entry.get("command", "")).strip()
        if c:
            seen_commands.add((t, c))
    return seen_keys, seen_commands


def _filter_duplicate_commands(
    existing_parsed: dict[str, Any],
    commands: list[dict[str, str]],
) -> list[dict[str, str]]:
    """Skip managed [[keys.command]] entries that collide with existing user commands."""
    seen_keys, seen_commands = _extract_existing_commands(existing_parsed)

    filtered: list[dict[str, str]] = []
    for entry in commands:
        k = entry.get("key", "").strip().lower()
        t = entry.get("type", "").strip()
        c = entry.get("command", "").strip()
        if k in seen_keys or (t, c) in seen_commands:
            continue
        filtered.append(entry)
    return filtered


def patch_config_text(
    existing_text: str,
    stock: bool = False,
    bin_dir: str | Path | None = None,
) -> str:
    """Merge the ntw-omarchy-herdr-patches profile into existing_text non-destructively."""
    if existing_text.strip():
        # Refuse to modify invalid TOML.
        tomllib.loads(existing_text)

    bindings, workspace_jumps, commands = load_profile(stock=stock, bin_dir=bin_dir)
    stripped_text, _ = strip_managed_blocks(existing_text)
    if SHADOWED_PREFIX in stripped_text:
        stripped_text, _ = _unshadow_keys_individually(stripped_text)
    existing_parsed = tomllib.loads(stripped_text) if stripped_text.strip() else {}

    managed_keys_lines = render_keys_block(bindings)
    filtered_jumps = _filter_duplicate_workspace_jumps(existing_parsed, workspace_jumps)
    managed_jumps_lines = render_workspace_jumps_block(filtered_jumps)
    filtered_commands = _filter_duplicate_commands(existing_parsed, commands)
    managed_commands_lines = render_commands_block(filtered_commands)

    lines = stripped_text.splitlines()
    span = _find_keys_table_span(lines)

    if span is not None:
        start, end = span
        before = lines[: start + 1]
        body = _shadow_overlapping_keys(lines[start + 1 : end], set(bindings.keys()))
        after = lines[end:]

        while body and body[-1].strip() == "":
            body.pop()

        new_lines = list(before)
        if body:
            new_lines.extend(body)
            new_lines.append("")
        new_lines.extend(managed_keys_lines)
        if after:
            new_lines.append("")
            while after and after[0].strip() == "":
                after.pop(0)
            new_lines.extend(after)
    else:
        new_lines = list(lines)
        if new_lines and new_lines[-1].strip() != "":
            new_lines.append("")
        new_lines.append("[keys]")
        new_lines.extend(managed_keys_lines)

    if managed_jumps_lines:
        if new_lines and new_lines[-1].strip() != "":
            new_lines.append("")
        new_lines.extend(managed_jumps_lines)

    if managed_commands_lines:
        if new_lines and new_lines[-1].strip() != "":
            new_lines.append("")
        new_lines.extend(managed_commands_lines)

    rendered = _collapse_trailing_and_extra_blanks(new_lines)
    # Validate final TOML before returning.
    tomllib.loads(rendered)
    return rendered


def remove_config_text(existing_text: str) -> tuple[str, bool]:
    """Strip managed blocks and restore shadowed keys, validating the result."""
    if existing_text.strip():
        tomllib.loads(existing_text)

    stripped_text, removed = strip_managed_blocks(existing_text)
    unshadowed_any = False
    if SHADOWED_PREFIX in stripped_text:
        stripped_text, unshadowed_any = _unshadow_keys_individually(stripped_text)

    if not removed and not unshadowed_any:
        return existing_text, False

    cleaned = _remove_empty_keys_table(stripped_text)
    if cleaned.strip():
        tomllib.loads(cleaned)
    return cleaned, (cleaned != existing_text)


def _create_backup(target: Path) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    data = target.read_bytes()
    counter = 0
    while True:
        suffix = f".bak.{stamp}" if counter == 0 else f".bak.{stamp}.{counter}"
        backup = target.with_name(f"{target.name}{suffix}")
        try:
            fd = os.open(
                backup,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                0o600,
            )
        except FileExistsError:
            counter += 1
            continue
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        return backup


def _atomic_write_text(target: Path, content: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def cmd_config(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser()

    if args.check:
        if not target.exists():
            print(f"MISSING: {target} does not exist", file=sys.stderr)
            return 1
        raw = target.read_text(encoding="utf-8")
        try:
            parsed = tomllib.loads(raw)
        except tomllib.TOMLDecodeError as exc:
            print(f"INVALID TOML: {target}: {exc}", file=sys.stderr)
            return 1
        if MANAGED_BEGIN_PREFIX not in raw or MANAGED_END_PREFIX not in raw:
            print(
                f"NOT CONFIGURED: {target} has no ntw-omarchy-herdr-patches block",
                file=sys.stderr,
            )
            return 1
        bindings, workspace_jumps, commands = load_profile(
            stock=args.stock, bin_dir=args.bin_dir
        )
        keys_table = parsed.get("keys", {})
        if not isinstance(keys_table, dict):
            print(
                f"MISMATCH: [keys] is not a table in {target}",
                file=sys.stderr,
            )
            return 1
        missing_or_wrong = [k for k, v in bindings.items() if keys_table.get(k) != v]
        seen_jump_keys = _extract_existing_workspace_jumps(parsed)
        missing_jumps = [
            str(j["key"])
            for j in workspace_jumps
            if str(j.get("key", "")).strip().lower() not in seen_jump_keys
        ]
        seen_keys, seen_commands = _extract_existing_commands(parsed)
        missing_cmds = [
            c["key"]
            for c in commands
            if c.get("key", "").strip().lower() not in seen_keys
            and (c.get("type", "").strip(), c.get("command", "").strip())
            not in seen_commands
        ]
        if missing_or_wrong or missing_jumps or missing_cmds:
            if missing_or_wrong:
                print(
                    f"MISMATCH: keys differ in {target}: {', '.join(missing_or_wrong)}",
                    file=sys.stderr,
                )
            if missing_jumps:
                print(
                    f"MISMATCH: missing [[keys.workspace_jump]] keys in {target}: "
                    f"{', '.join(missing_jumps)}",
                    file=sys.stderr,
                )
            if missing_cmds:
                print(
                    f"MISMATCH: missing [[keys.command]] keys in {target}: "
                    f"{', '.join(missing_cmds)}",
                    file=sys.stderr,
                )
            return 1
        print(f"OK: {target} is valid and configured")
        return 0

    existing_text = target.read_text(encoding="utf-8") if target.exists() else ""

    if args.apply:
        try:
            rendered = patch_config_text(
                existing_text, stock=args.stock, bin_dir=args.bin_dir
            )
        except (tomllib.TOMLDecodeError, ValueError) as exc:
            print(f"Error: refusing to modify {target}: {exc}", file=sys.stderr)
            return 1

        if target.exists() and existing_text == rendered:
            print(f"Already up to date: {target}")
            return 0

        mode_label = (
            "stock Herdr v0.9.5" if args.stock else "full (patched Herdr v0.9.5)"
        )
        if args.dry_run:
            action = "update" if target.exists() else "create"
            print(f"[dry-run] Would {action} {target} ({mode_label})")
            return 0

        if target.exists():
            backup = _create_backup(target)
            print(f"Backed up existing config to {backup}")
        _atomic_write_text(target, rendered)
        print(f"Configured {target} ({mode_label})")
        return 0

    if args.remove:
        if not target.exists():
            print(f"Nothing to remove: {target} does not exist")
            return 0
        try:
            cleaned, changed = remove_config_text(existing_text)
        except (tomllib.TOMLDecodeError, ValueError) as exc:
            print(f"Error: refusing to modify {target}: {exc}", file=sys.stderr)
            return 1
        if not changed:
            print(f"Nothing to remove: no ntw-omarchy-herdr-patches block in {target}")
            return 0
        if args.dry_run:
            print(
                f"[dry-run] Would remove ntw-omarchy-herdr-patches blocks from {target}"
            )
            return 0
        backup = _create_backup(target)
        print(f"Backed up existing config to {backup}")
        _atomic_write_text(target, cleaned)
        print(f"Removed ntw-omarchy-herdr-patches blocks from {target}")
        return 0

    return 2


def _cheatsheet_is_managed(target: Path, marker: Path | None) -> bool:
    """Return True if target matches our bundled cheatsheet or a recorded install marker."""
    target_bytes = target.read_bytes()
    if SOURCE_CHEATSHEET.exists() and target_bytes == SOURCE_CHEATSHEET.read_bytes():
        return True
    if marker is not None and marker.exists():
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        if isinstance(data, dict):
            recorded_target = data.get("target")
            recorded_sha = data.get("sha256")
            if (
                isinstance(recorded_target, str)
                and isinstance(recorded_sha, str)
                and Path(recorded_target).resolve(strict=False)
                == target.resolve(strict=False)
                and recorded_sha == hashlib.sha256(target_bytes).hexdigest()
            ):
                return True
    return False


def _write_cheatsheet_marker(marker: Path, target: Path, content: str) -> None:
    payload = {
        "target": str(target.resolve(strict=False)),
        "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
    }
    _atomic_write_text(marker, json.dumps(payload, indent=2) + "\n")


def cmd_cheatsheet(args: argparse.Namespace) -> int:
    target = Path(args.target).expanduser()
    marker = Path(args.marker).expanduser() if args.marker else None

    if args.apply:
        if not SOURCE_CHEATSHEET.exists():
            print(
                f"Error: source cheatsheet not found: {SOURCE_CHEATSHEET}",
                file=sys.stderr,
            )
            return 1
        content = SOURCE_CHEATSHEET.read_text(encoding="utf-8")
        json.loads(content)  # Validate source JSON before touching anything.

        if target.exists() and target.read_text(encoding="utf-8") == content:
            if marker is not None and not args.dry_run:
                _write_cheatsheet_marker(marker, target, content)
            print(f"Already up to date: {target}")
            return 0

        if args.dry_run:
            action = "update" if target.exists() else "install"
            print(f"[dry-run] Would {action} cheatsheet override at {target}")
            return 0

        if target.exists():
            backup = _create_backup(target)
            print(f"Backed up existing cheatsheet to {backup}")
        _atomic_write_text(target, content)
        if marker is not None:
            _write_cheatsheet_marker(marker, target, content)
        print(f"Installed cheatsheet override to {target}")
        return 0

    if args.remove:
        if not target.exists():
            if marker is not None and marker.exists() and not args.dry_run:
                marker.unlink(missing_ok=True)
            print(f"Nothing to remove: {target} does not exist")
            return 0
        if not _cheatsheet_is_managed(target, marker):
            print(
                f"Skipping cheatsheet removal: {target} was not installed by ntw-omarchy-herdr-patches"
            )
            return 0
        if args.dry_run:
            print(f"[dry-run] Would remove {target}")
            return 0
        target.unlink()
        if marker is not None and marker.exists():
            marker.unlink(missing_ok=True)
        print(f"Removed {target}")
        return 0

    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="configure-herdr.py",
        description="Non-destructively configure Herdr keybindings and omarchy-cheatsheet.",
    )
    subparsers = parser.add_subparsers(dest="subcommand", required=True)

    config_parser = subparsers.add_parser(
        "config",
        help="Manage the ntw-omarchy-herdr-patches block in Herdr's config.toml",
    )
    config_mode = config_parser.add_mutually_exclusive_group(required=True)
    config_mode.add_argument(
        "--apply", action="store_true", help="Merge key profile into target"
    )
    config_mode.add_argument(
        "--remove", action="store_true", help="Remove managed blocks"
    )
    config_mode.add_argument(
        "--check", action="store_true", help="Verify target is configured"
    )
    config_parser.add_argument(
        "--stock",
        action="store_true",
        help="Use stock Herdr v0.9.5 bindings only (omit pageup/pagedown/home/end and [[keys.workspace_jump]])",
    )
    config_parser.add_argument(
        "--bin-dir",
        default=None,
        help="Directory containing helper scripts (default: ~/.local/bin)",
    )
    config_parser.add_argument(
        "--target",
        default=str(DEFAULT_CONFIG_TARGET),
        help=f"Path to Herdr config.toml (default: {DEFAULT_CONFIG_TARGET})",
    )
    config_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and report planned changes without modifying files",
    )

    cs_parser = subparsers.add_parser(
        "cheatsheet",
        help="Manage the omarchy-cheatsheet tui_herdr.json override",
    )
    cs_mode = cs_parser.add_mutually_exclusive_group(required=True)
    cs_mode.add_argument(
        "--apply", action="store_true", help="Install tui_herdr.json override"
    )
    cs_mode.add_argument(
        "--remove", action="store_true", help="Remove tui_herdr.json override"
    )
    cs_parser.add_argument(
        "--target",
        default=str(DEFAULT_CHEATSHEET_TARGET),
        help=f"Destination path (default: {DEFAULT_CHEATSHEET_TARGET})",
    )
    cs_parser.add_argument(
        "--marker",
        default=None,
        help="Optional marker file recording the installed cheatsheet path and hash",
    )
    cs_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report planned changes without modifying files",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.subcommand == "config":
        return cmd_config(args)
    if args.subcommand == "cheatsheet":
        return cmd_cheatsheet(args)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
