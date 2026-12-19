"""Sandboxed HOME tests verifying portable tri-harness & single-harness Agent installation."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "scripts/install_links.sh"


def _run_installer(fake_home: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["HOME"] = str(fake_home)
    return subprocess.run(
        ["bash", str(INSTALLER), *args],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_auto_install_fresh_antigravity_only_machine_without_fiji(tmp_path):
    fake_home = tmp_path / "home_agy"
    (fake_home / ".gemini/config").mkdir(parents=True)

    r_inst = _run_installer(fake_home, "--target", "auto")
    assert r_inst.returncode == 0, r_inst.stderr

    r_ver = _run_installer(fake_home, "--target", "auto", "--verify")
    assert r_ver.returncode == 0, r_ver.stdout + r_ver.stderr

    assert (fake_home / ".gemini/config/plugins/staining-workflow/plugin.json").exists()
    assert not (fake_home / ".agents/skills/staining-analysis-presentation").exists()
    # Must NOT create ~/.codex or ~/.claude directories when user only has Antigravity
    assert not (fake_home / ".codex/AGENTS.md").exists()
    assert not (fake_home / ".claude/skills/staining-analysis-presentation").exists()


def test_auto_install_codex_only_machine_and_no_agents_md_flag(tmp_path):
    fake_home = tmp_path / "home_codex"
    (fake_home / ".codex/skills").mkdir(parents=True)
    (fake_home / ".codex/AGENTS.md").write_text("# User Rules\n", encoding="utf-8")

    # Test opt-out of modifying ~/.codex/AGENTS.md
    r_inst = _run_installer(fake_home, "--target", "codex", "--no-codex-agents-md")
    assert r_inst.returncode == 0, r_inst.stderr
    assert (fake_home / ".codex/skills/staining-analysis-presentation/SKILL.md").exists()
    assert "STAINING-WORKFLOW:START" not in (fake_home / ".codex/AGENTS.md").read_text(encoding="utf-8")

    # Now run standard codex target -> appends delimited block idempotently
    assert _run_installer(fake_home, "--target", "codex").returncode == 0
    assert _run_installer(fake_home, "--target", "codex", "--verify").returncode == 0
    agents_txt = (fake_home / ".codex/AGENTS.md").read_text(encoding="utf-8")
    assert agents_txt.count("<!-- STAINING-WORKFLOW:START -->") == 1


def test_auto_install_all_three_harnesses_with_fiji(tmp_path):
    fake_home = tmp_path / "home_all"
    (fake_home / ".gemini/config").mkdir(parents=True)
    (fake_home / ".codex/skills/fiji-skill").mkdir(parents=True)
    (fake_home / ".codex/skills/fiji-skill/SKILL.md").write_text("---\nname: fiji-skill\n---\n", encoding="utf-8")
    (fake_home / ".claude/skills").mkdir(parents=True)

    assert _run_installer(fake_home, "--target", "auto").returncode == 0
    r_ver = _run_installer(fake_home, "--target", "auto", "--verify")
    assert r_ver.returncode == 0, r_ver.stdout + r_ver.stderr
    assert (fake_home / ".agents/skills/fiji-skill").is_symlink()
    assert (fake_home / ".claude/skills/fiji-skill").is_symlink()
    assert (fake_home / ".codex/skills/staining-analysis-presentation").is_symlink()
    assert (fake_home / ".claude/skills/staining-analysis-presentation").is_symlink()
