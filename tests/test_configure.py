"""Unit tests for scripts/configure-herdr.py."""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import tempfile
import tomllib
import unittest
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_DIR / "scripts" / "configure-herdr.py"
SOURCE_CHEATSHEET = REPO_DIR / "config" / "tui_herdr.json"


def _load_module():
    spec = importlib.util.spec_from_file_location("configure_herdr", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cfg = _load_module()


class ConfigureHerdrTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_fresh_config_apply_and_check(self) -> None:
        target = self.tmp_dir / "nested" / "herdr" / "config.toml"
        rc = cfg.main(["config", "--apply", "--target", str(target)])
        self.assertEqual(rc, 0)
        self.assertTrue(target.exists())

        text = target.read_text(encoding="utf-8")
        parsed = tomllib.loads(text)
        keys = parsed["keys"]

        self.assertEqual(keys["prefix"], "ctrl+space")
        self.assertEqual(keys["resize_pane_left"], "")
        self.assertEqual(
            keys["previous_workspace"], ["prefix+shift+p", "ctrl+alt+pageup"]
        )
        self.assertEqual(keys["previous_workspace_10"], "ctrl+alt+home")
        self.assertEqual(len(keys["command"]), 3)
        self.assertEqual(keys["command"][0]["key"], "ctrl+alt+0")

        # No backup should be created for a fresh file.
        backups = list(target.parent.glob("config.toml.bak.*"))
        self.assertEqual(backups, [])

        # --check must succeed.
        self.assertEqual(cfg.main(["config", "--check", "--target", str(target)]), 0)

    def test_existing_config_preserves_unrelated_sections_and_custom_keys(self) -> None:
        target = self.tmp_dir / "config.toml"
        original = """# Top-level user comment
[theme]
name = "catppuccin-mocha"
opacity = 0.95

[font]
family = "JetBrainsMono Nerd Font"
size = 13

[agents]
default = "claude"

[keys]
# User's own key comment
prefix = "ctrl+a"
new_tab = [
    "ctrl+t",
    "prefix+t",
]
my_custom_action = "ctrl+alt+y"

[machines]
main = "omarchy-main"

[[keys.command]]
key = "ctrl+alt+9"
type = "shell"
command = "~/bin/my-custom-tool"

[[keys.command]]
key = "ctrl+alt+0"
type = "shell"
command = "~/.local/bin/herdr-last-tab"
"""
        target.write_text(original, encoding="utf-8")

        rc = cfg.main(["config", "--apply", "--target", str(target)])
        self.assertEqual(rc, 0)

        # Backup created with exact original content.
        backups = list(target.parent.glob("config.toml.bak.*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), original)

        updated = target.read_text(encoding="utf-8")
        self.assertIn("# Top-level user comment", updated)
        self.assertIn("# User's own key comment", updated)

        parsed = tomllib.loads(updated)
        # Unrelated sections completely intact.
        self.assertEqual(parsed["theme"], {"name": "catppuccin-mocha", "opacity": 0.95})
        self.assertEqual(
            parsed["font"], {"family": "JetBrainsMono Nerd Font", "size": 13}
        )
        self.assertEqual(parsed["agents"], {"default": "claude"})
        self.assertEqual(parsed["machines"], {"main": "omarchy-main"})

        # Custom key in [keys] survived, overlapping keys updated to managed values.
        self.assertEqual(parsed["keys"]["my_custom_action"], "ctrl+alt+y")
        self.assertEqual(parsed["keys"]["prefix"], "ctrl+space")
        self.assertEqual(parsed["keys"]["new_tab"], ["prefix+c", "ctrl+alt+t"])

        # Existing custom [[keys.command]] survived and ctrl+alt+0 was NOT duplicated.
        cmd_keys = [entry["key"] for entry in parsed["keys"]["command"]]
        self.assertEqual(cmd_keys.count("ctrl+alt+9"), 1)
        self.assertEqual(cmd_keys.count("ctrl+alt+0"), 1)
        self.assertIn("ctrl+alt+shift+pageup", cmd_keys)
        self.assertIn("ctrl+alt+shift+pagedown", cmd_keys)

    def test_idempotency(self) -> None:
        target = self.tmp_dir / "config.toml"
        target.write_text(
            '[theme]\nname = "nord"\n\n[keys]\nprefix = "ctrl+b"\n', encoding="utf-8"
        )

        self.assertEqual(cfg.main(["config", "--apply", "--target", str(target)]), 0)
        first = target.read_text(encoding="utf-8")
        backups_after_first = list(target.parent.glob("config.toml.bak.*"))
        self.assertEqual(len(backups_after_first), 1)

        self.assertEqual(cfg.main(["config", "--apply", "--target", str(target)]), 0)
        second = target.read_text(encoding="utf-8")
        backups_after_second = list(target.parent.glob("config.toml.bak.*"))

        self.assertEqual(first, second)
        self.assertEqual(len(backups_after_second), 1)
        tomllib.loads(second)

    def test_stock_mode_omits_patched_keys_and_commands(self) -> None:
        target = self.tmp_dir / "config.toml"
        rc = cfg.main(["config", "--apply", "--stock", "--target", str(target)])
        self.assertEqual(rc, 0)

        text = target.read_text(encoding="utf-8")
        parsed = tomllib.loads(text)
        keys = parsed["keys"]

        # Stock-compatible keys present.
        self.assertEqual(keys["prefix"], "ctrl+space")
        self.assertEqual(keys["resize_pane_left"], "")
        self.assertEqual(keys["resize_pane_down"], "")
        self.assertEqual(keys["resize_pane_up"], "")
        self.assertEqual(keys["resize_pane_right"], "")
        self.assertEqual(keys["previous_workspace"], "prefix+shift+p")
        self.assertEqual(keys["next_workspace"], "prefix+shift+n")

        # Patched-only *_10 keys omitted.
        for patched_key in (
            "previous_workspace_10",
            "next_workspace_10",
            "move_workspace_up_10",
            "move_workspace_down_10",
        ):
            self.assertNotIn(patched_key, keys)

        # No pageup/pagedown/home/end anywhere in values.
        for key, value in keys.items():
            if key == "command":
                continue
            chords = [value] if isinstance(value, str) else value
            for chord in chords:
                tokens = {t.lower() for t in chord.split("+")}
                self.assertTrue(
                    tokens.isdisjoint({"pageup", "pagedown", "home", "end"})
                )

        # Only ctrl+alt+0 command remains.
        self.assertEqual(len(keys["command"]), 1)
        self.assertEqual(keys["command"][0]["key"], "ctrl+alt+0")

        # --check --stock passes, full --check fails.
        self.assertEqual(
            cfg.main(["config", "--check", "--stock", "--target", str(target)]), 0
        )
        self.assertEqual(cfg.main(["config", "--check", "--target", str(target)]), 1)

    def test_remove_strips_managed_blocks_and_restores_user_config(self) -> None:
        target = self.tmp_dir / "config.toml"
        original = """[theme]
name = "tokyo-night"

[keys]
prefix = "ctrl+a"
my_custom_key = "ctrl+k"

[agents]
default = "codex"
"""
        target.write_text(original, encoding="utf-8")

        self.assertEqual(cfg.main(["config", "--apply", "--target", str(target)]), 0)
        self.assertEqual(cfg.main(["config", "--remove", "--target", str(target)]), 0)

        after = target.read_text(encoding="utf-8")
        self.assertNotIn("omarchy-herdr-patches", after)
        parsed = tomllib.loads(after)
        self.assertEqual(parsed["theme"], {"name": "tokyo-night"})
        self.assertEqual(parsed["agents"], {"default": "codex"})
        self.assertEqual(
            parsed["keys"], {"prefix": "ctrl+a", "my_custom_key": "ctrl+k"}
        )
        self.assertEqual(cfg.main(["config", "--check", "--target", str(target)]), 1)

    def test_remove_drops_empty_created_keys_section(self) -> None:
        target = self.tmp_dir / "config.toml"
        target.write_text('[theme]\nname = "gruvbox"\n', encoding="utf-8")

        self.assertEqual(cfg.main(["config", "--apply", "--target", str(target)]), 0)
        self.assertEqual(cfg.main(["config", "--remove", "--target", str(target)]), 0)

        after = target.read_text(encoding="utf-8")
        self.assertNotIn("[keys]", after)
        parsed = tomllib.loads(after)
        self.assertEqual(parsed, {"theme": {"name": "gruvbox"}})

    def test_dry_run_leaves_target_untouched(self) -> None:
        missing_target = self.tmp_dir / "missing.toml"
        self.assertEqual(
            cfg.main(
                ["config", "--apply", "--dry-run", "--target", str(missing_target)]
            ),
            0,
        )
        self.assertFalse(missing_target.exists())

        existing_target = self.tmp_dir / "existing.toml"
        original = '[theme]\nname = "dracula"\n'
        existing_target.write_text(original, encoding="utf-8")
        self.assertEqual(
            cfg.main(
                ["config", "--apply", "--dry-run", "--target", str(existing_target)]
            ),
            0,
        )
        self.assertEqual(existing_target.read_text(encoding="utf-8"), original)
        self.assertEqual(list(existing_target.parent.glob("existing.toml.bak.*")), [])

    def test_invalid_toml_is_rejected(self) -> None:
        target = self.tmp_dir / "broken.toml"
        broken = "[theme\nname = 'oops'\n"
        target.write_text(broken, encoding="utf-8")

        rc = cfg.main(["config", "--apply", "--target", str(target)])
        self.assertEqual(rc, 1)
        self.assertEqual(target.read_text(encoding="utf-8"), broken)

    def test_cheatsheet_apply_backup_dry_run_and_remove(self) -> None:
        target = self.tmp_dir / "shortcuts" / "tui_herdr.json"

        # Dry run on missing target.
        self.assertEqual(
            cfg.main(["cheatsheet", "--apply", "--dry-run", "--target", str(target)]),
            0,
        )
        self.assertFalse(target.exists())

        # Existing file gets backed up on apply.
        target.parent.mkdir(parents=True, exist_ok=True)
        old_content = '{"custom": true}\n'
        target.write_text(old_content, encoding="utf-8")

        self.assertEqual(
            cfg.main(["cheatsheet", "--apply", "--target", str(target)]), 0
        )
        self.assertEqual(
            target.read_text(encoding="utf-8"),
            SOURCE_CHEATSHEET.read_text(encoding="utf-8"),
        )
        # Valid JSON.
        json.loads(target.read_text(encoding="utf-8"))
        backups = list(target.parent.glob("tui_herdr.json.bak.*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), old_content)

        # Idempotent re-apply creates no extra backup.
        self.assertEqual(
            cfg.main(["cheatsheet", "--apply", "--target", str(target)]), 0
        )
        self.assertEqual(len(list(target.parent.glob("tui_herdr.json.bak.*"))), 1)

        # Remove dry-run leaves file in place.
        self.assertEqual(
            cfg.main(["cheatsheet", "--remove", "--dry-run", "--target", str(target)]),
            0,
        )
        self.assertTrue(target.exists())

        # Remove deletes target.
        self.assertEqual(
            cfg.main(["cheatsheet", "--remove", "--target", str(target)]), 0
        )
        self.assertFalse(target.exists())

    def test_install_sh_dry_run_smoke(self) -> None:
        result = subprocess.run(
            [
                str(REPO_DIR / "install.sh"),
                "--dry-run",
                "--config",
                "--stock",
                "--cheatsheet",
                "--helpers",
            ],
            capture_output=True,
            text=True,
            check=False,
            env={"HOME": str(self.tmp_dir), "PATH": "/usr/local/bin:/usr/bin:/bin"},
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("[dry-run]", result.stdout)

    def test_install_sh_build_dry_run(self) -> None:
        xdg_config = self.tmp_dir / "xdg-config"
        xdg_data = self.tmp_dir / "xdg-data"
        xdg_cache = self.tmp_dir / "xdg-cache"
        bin_dir = self.tmp_dir / "custom-bin"
        env = {
            "HOME": str(self.tmp_dir),
            "XDG_CONFIG_HOME": str(xdg_config),
            "XDG_DATA_HOME": str(xdg_data),
            "XDG_CACHE_HOME": str(xdg_cache),
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        }
        result = subprocess.run(
            [
                str(REPO_DIR / "install.sh"),
                "--build",
                "--dry-run",
                "--bin-dir",
                str(bin_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        out = result.stdout
        self.assertIn("Do NOT report issues", out)
        self.assertIn("v0.9.5", out)
        self.assertIn("git clone --branch v0.9.5", out)
        self.assertIn("am --3way", out)
        self.assertIn("cargo build --release", out)
        self.assertIn(str(bin_dir / "herdr"), out)
        self.assertIn(str(bin_dir / "herdr-last-tab"), out)
        self.assertIn(str(bin_dir / "herdr-workspace-shift"), out)
        self.assertIn("config.toml", out)
        self.assertIn("tui_herdr.json", out)
        self.assertIn("herdr server stop", out)

        # Dry-run must not create any files or directories.
        self.assertFalse(xdg_config.exists())
        self.assertFalse(xdg_data.exists())
        self.assertFalse(xdg_cache.exists())
        self.assertFalse(bin_dir.exists())

    def test_install_sh_uninstall_dry_run(self) -> None:
        xdg_config = self.tmp_dir / "xdg-config"
        xdg_data = self.tmp_dir / "xdg-data"
        xdg_cache = self.tmp_dir / "xdg-cache"
        bin_dir = self.tmp_dir / "custom-bin"

        # Seed existing files to verify --dry-run does not touch them.
        bin_dir.mkdir(parents=True)
        fake_herdr = bin_dir / "herdr"
        fake_herdr.write_text("#!/bin/sh\n", encoding="utf-8")
        marker = xdg_data / "omarchy-herdr-patches" / "installed-binary"
        marker.parent.mkdir(parents=True)
        marker.write_text(f"{fake_herdr}\n", encoding="utf-8")
        helper = bin_dir / "herdr-last-tab"
        helper.write_text("#!/bin/sh\n", encoding="utf-8")
        cheatsheet = xdg_data / "omarchy-cheatsheet" / "shortcuts" / "tui_herdr.json"
        cheatsheet.parent.mkdir(parents=True)
        cheatsheet.write_text("{}\n", encoding="utf-8")

        env = {
            "HOME": str(self.tmp_dir),
            "XDG_CONFIG_HOME": str(xdg_config),
            "XDG_DATA_HOME": str(xdg_data),
            "XDG_CACHE_HOME": str(xdg_cache),
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        }
        result = subprocess.run(
            [
                str(REPO_DIR / "install.sh"),
                "--uninstall",
                "--dry-run",
                "--bin-dir",
                str(bin_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        out = result.stdout
        self.assertIn("[dry-run]", out)
        self.assertIn(str(fake_herdr), out)
        self.assertIn(str(helper), out)
        self.assertIn(str(cheatsheet), out)

        # All seeded files must remain untouched.
        self.assertTrue(fake_herdr.exists())
        self.assertTrue(marker.exists())
        self.assertTrue(helper.exists())
        self.assertTrue(cheatsheet.exists())

    def test_install_sh_uninstall_end_to_end(self) -> None:
        xdg_config = self.tmp_dir / "xdg-config"
        xdg_data = self.tmp_dir / "xdg-data"
        xdg_cache = self.tmp_dir / "xdg-cache"
        bin_dir = self.tmp_dir / "custom-bin"
        env = {
            "HOME": str(self.tmp_dir),
            "XDG_CONFIG_HOME": str(xdg_config),
            "XDG_DATA_HOME": str(xdg_data),
            "XDG_CACHE_HOME": str(xdg_cache),
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        }

        # Seed unrelated user config, then install helpers/config/cheatsheet via install.sh.
        config_path = xdg_config / "herdr" / "config.toml"
        config_path.parent.mkdir(parents=True)
        config_path.write_text(
            '[theme]\nname = "catppuccin-mocha"\n\n[agents]\ndefault = "claude"\n',
            encoding="utf-8",
        )
        setup_result = subprocess.run(
            [
                str(REPO_DIR / "install.sh"),
                "--bin-dir",
                str(bin_dir),
                "--helpers",
                "--config",
                "--cheatsheet",
            ],
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(setup_result.returncode, 0, msg=setup_result.stderr)

        # Add a fake marked binary and fake build cache.
        fake_herdr = bin_dir / "herdr"
        fake_herdr.write_text("#!/bin/sh\necho patched\n", encoding="utf-8")
        state_dir = xdg_data / "omarchy-herdr-patches"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / "installed-binary").write_text(f"{fake_herdr}\n", encoding="utf-8")
        build_dir = xdg_cache / "omarchy-herdr-patches" / "herdr-v0.9.5"
        build_dir.mkdir(parents=True, exist_ok=True)
        (build_dir / "Cargo.toml").write_text("[package]\n", encoding="utf-8")

        cheatsheet_path = (
            xdg_data / "omarchy-cheatsheet" / "shortcuts" / "tui_herdr.json"
        )
        self.assertTrue(fake_herdr.exists())
        self.assertTrue((bin_dir / "herdr-last-tab").exists())
        self.assertTrue((bin_dir / "herdr-workspace-shift").exists())
        self.assertTrue(cheatsheet_path.exists())
        self.assertIn("omarchy-herdr-patches", config_path.read_text(encoding="utf-8"))

        # Run --uninstall.
        uninstall_result = subprocess.run(
            [
                str(REPO_DIR / "install.sh"),
                "--uninstall",
                "--bin-dir",
                str(bin_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(uninstall_result.returncode, 0, msg=uninstall_result.stderr)
        self.assertIn("Stock /usr/bin/herdr is untouched", uninstall_result.stdout)

        # Binary, helpers, cheatsheet, build cache, and state dir are all removed.
        self.assertFalse(fake_herdr.exists())
        self.assertFalse((bin_dir / "herdr-last-tab").exists())
        self.assertFalse((bin_dir / "herdr-workspace-shift").exists())
        self.assertFalse(cheatsheet_path.exists())
        self.assertFalse(build_dir.exists())
        self.assertFalse(state_dir.exists())

        # Unrelated config.toml sections survive intact and managed blocks are gone.
        after_config = config_path.read_text(encoding="utf-8")
        self.assertNotIn("omarchy-herdr-patches", after_config)
        parsed = tomllib.loads(after_config)
        self.assertEqual(
            parsed,
            {"theme": {"name": "catppuccin-mocha"}, "agents": {"default": "claude"}},
        )

    def test_install_sh_uninstall_leaves_unmarked_binary_alone(self) -> None:
        xdg_config = self.tmp_dir / "xdg-config"
        xdg_data = self.tmp_dir / "xdg-data"
        xdg_cache = self.tmp_dir / "xdg-cache"
        bin_dir = self.tmp_dir / "custom-bin"
        bin_dir.mkdir(parents=True)
        unmarked_herdr = bin_dir / "herdr"
        unmarked_herdr.write_text("#!/bin/sh\necho user-binary\n", encoding="utf-8")

        env = {
            "HOME": str(self.tmp_dir),
            "XDG_CONFIG_HOME": str(xdg_config),
            "XDG_DATA_HOME": str(xdg_data),
            "XDG_CACHE_HOME": str(xdg_cache),
            "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        }
        result = subprocess.run(
            [
                str(REPO_DIR / "install.sh"),
                "--uninstall",
                "--bin-dir",
                str(bin_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
            env=env,
        )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertTrue(unmarked_herdr.exists())


if __name__ == "__main__":
    unittest.main()
