import json
import subprocess
from pathlib import Path

import pytest

from jarvis import agents


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A fake home with every agent installed and a recording CLI runner."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setattr(agents.sys, "platform", "darwin")
    monkeypatch.setattr(agents.shutil, "which", lambda name: f"/usr/local/bin/{name}")
    (home / "Applications" / "Claude.app").mkdir(parents=True)
    calls: list[list[str]] = []

    def run(argv, code=1):
        calls.append(argv)
        rc = 1 if argv[:3] == ["claude", "mcp", "get"] else 0
        return subprocess.CompletedProcess(argv, rc, "", "")

    return home, calls, run


def test_detect_finds_all_three(env):
    home, _, _ = env
    assert [a.name for a in agents.detect(home)] == ["claude", "claude-desktop", "pi"]


def test_pi_registers_direct_and_links_skills(env):
    home, calls, run = env
    r = agents.connect("pi", run=run, home=home)
    assert r["ok"] and r["mcp"]["status"] == "registered"
    argv = calls[0]
    assert argv[:4] == ["pi", "mcp", "add", "jarvis"] and "direct" in argv
    assert argv[-2:] == ["/usr/local/bin/jarvis", "serve"]
    linked = home / ".agents" / "skills" / "projects"
    assert linked.is_symlink() and (linked / "SKILL.md").is_file()
    # again: our own links are re-pointed, not refused
    assert agents.connect("pi", run=run, home=home)["ok"]


def test_foreign_skill_is_kept_unless_forced(env):
    home, _, run = env
    mine = home / ".agents" / "skills" / "blog"
    mine.mkdir(parents=True)
    (mine / "SKILL.md").write_text("---\nname: blog\n---\nmy own\n")
    r = agents.connect("pi", run=run, home=home)
    assert not r["ok"] and (mine / "SKILL.md").read_text().endswith("my own\n")
    r = agents.connect("pi", force=True, run=run, home=home)
    assert r["ok"] and any("moved_aside" in s for s in r["skills"])


def test_claude_with_plugin_does_nothing(env):
    home, calls, run = env
    plugins = home / ".claude" / "plugins"
    plugins.mkdir(parents=True)
    (plugins / "installed_plugins.json").write_text(
        json.dumps({"version": 2, "plugins": {"jarvis@jarvis": []}})
    )
    r = agents.connect("claude", run=run, home=home)
    assert r["ok"] and calls == [] and "plugin" in r["mcp"]["status"]
    assert not (home / ".claude" / "skills").exists()


def test_claude_without_plugin_registers(env):
    home, calls, run = env
    r = agents.connect("claude", run=run, home=home)
    assert r["ok"] and calls[1][:5] == ["claude", "mcp", "add", "--scope", "user"]
    assert (home / ".claude" / "skills" / "journal").is_symlink()


def test_desktop_config_is_merged_and_backed_up(env):
    home, _, run = env
    path = agents.desktop_config_path(home)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"mcpServers": {"Scrivener": {"command": "x"}}, "other": 1}))
    r = agents.connect("claude-desktop", run=run, home=home)
    assert r["ok"] and Path(r["backup"]).exists()
    data = json.loads(path.read_text())
    assert data["other"] == 1 and data["mcpServers"]["Scrivener"] == {"command": "x"}
    assert data["mcpServers"]["jarvis"] == {"command": "/usr/local/bin/jarvis", "args": ["serve"]}
    again = agents.connect("claude-desktop", run=run, home=home)
    assert again["mcp"]["status"] == "already registered" and "backup" not in again


def test_desktop_foreign_entry_needs_force(env):
    home, _, run = env
    path = agents.desktop_config_path(home)
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"mcpServers": {"jarvis": {"command": "someone-else"}}}))
    assert not agents.connect("claude-desktop", run=run, home=home)["ok"]
    assert agents.connect("claude-desktop", force=True, run=run, home=home)["ok"]


def test_desktop_bad_json_is_left_alone(env):
    home, _, run = env
    path = agents.desktop_config_path(home)
    path.parent.mkdir(parents=True)
    path.write_text("{oops")
    r = agents.connect("claude-desktop", run=run, home=home)
    assert not r["ok"] and path.read_text() == "{oops"


def test_unknown_agent():
    with pytest.raises(ValueError, match="unknown agent"):
        agents.connect("codex")
