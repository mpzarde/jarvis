import subprocess

import pytest

from jarvis import agents


def proc(code=0, out=""):
    return subprocess.CompletedProcess([], code, out, "")


def test_link_skills_creates_symlinks(tmp_path):
    results = agents.link_skills(tmp_path)
    names = {r["skill"] for r in results}
    assert {"jarvis", "morning"} <= names
    assert all(r["ok"] for r in results)
    assert (tmp_path / "morning").is_symlink()
    assert (tmp_path / "morning" / "SKILL.md").read_text().startswith("---\nname: morning")


def test_relinking_is_idempotent(tmp_path):
    agents.link_skills(tmp_path)
    assert all(r["ok"] for r in agents.link_skills(tmp_path))


def test_foreign_skill_is_never_overwritten(tmp_path):
    (tmp_path / "morning").mkdir()
    (tmp_path / "morning" / "SKILL.md").write_text("---\nname: morning\n---\nsomeone else's")
    result = next(r for r in agents.link_skills(tmp_path) if r["skill"] == "morning")
    assert result["ok"] is False and "--force" in result["error"]
    assert "someone else's" in (tmp_path / "morning" / "SKILL.md").read_text()


def test_force_moves_foreign_skill_aside(tmp_path):
    (tmp_path / "morning").mkdir()
    (tmp_path / "morning" / "SKILL.md").write_text("mine")
    result = next(r for r in agents.link_skills(tmp_path, force=True) if r["skill"] == "morning")
    assert result["ok"] and (tmp_path / "morning").is_symlink()
    assert (tmp_path / result["moved_aside"].split("/")[-1] / "SKILL.md").read_text() == "mine"


def test_foreign_symlink_is_kept(tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()
    (other / "SKILL.md").write_text("---\nname: other\n---\n")
    (tmp_path / "skills").mkdir()
    (tmp_path / "skills" / "morning").symlink_to(other)
    result = next(r for r in agents.link_skills(tmp_path / "skills") if r["skill"] == "morning")
    assert result["ok"] is False


def test_register_skips_when_already_there():
    calls = []
    run = lambda argv: calls.append(argv) or proc(0)  # noqa: E731
    result = agents.register_mcp(agents.AGENTS["claude"], run)
    assert result["status"] == "already registered" and len(calls) == 1


def test_register_adds_with_serve_command(monkeypatch):
    monkeypatch.setattr(agents, "serve_command", lambda: ["/bin/jarvis", "serve"])
    calls = []

    def run(argv):
        calls.append(argv)
        return proc(1) if argv[2] == "get" else proc(0)

    result = agents.register_mcp(agents.AGENTS["codex"], run)
    assert result["status"] == "registered"
    assert calls[-1] == ["codex", "mcp", "add", "jarvis", "--", "/bin/jarvis", "serve"]


def test_pi_add_replaces_without_get(monkeypatch):
    monkeypatch.setattr(agents, "serve_command", lambda: ["/bin/jarvis", "serve"])
    calls = []
    agents.register_mcp(agents.AGENTS["pi"], lambda argv: calls.append(argv) or proc(0))
    argv = calls[0]
    assert argv[:4] == ["pi", "mcp", "add", "jarvis"]
    assert argv[argv.index("--exposure") + 1] == "direct"  # not hidden behind codemode
    assert argv[-3:] == ["--", "/bin/jarvis", "serve"]


def test_serve_command_passes_custom_config(monkeypatch):
    monkeypatch.setenv("JARVIS_CONFIG", "/tmp/x/config.toml")
    command = agents.serve_command()
    assert command[1:] == ["--config", "/tmp/x/config.toml", "serve"]


def test_connect_unknown_agent():
    with pytest.raises(ValueError, match="unknown agent"):
        agents.connect("emacs")
