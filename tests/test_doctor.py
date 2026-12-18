import asyncio
import json
import subprocess
from pathlib import Path

import pytest

from jarvis import agents, doctor, secret_entry
from jarvis import settings as st
from jarvis import setup as s
from jarvis.config import load
from jarvis.core import Jarvis
from jarvis.server import build


@pytest.fixture
def env(tmp_path, monkeypatch):
    """A fake home: every tool installed, pi installed but not connected."""
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("KB_USER", "Sam")
    monkeypatch.setattr(secret_entry, "keyring_usable", lambda: False)
    monkeypatch.setattr(agents.sys, "platform", "darwin")
    real_which = agents.shutil.which
    installed = {"pi"} | {t[0] for t in doctor.TOOLS}  # whatever this machine has
    monkeypatch.setattr(  # pi installed; claude not (so the real one isn't touched)
        agents.shutil,
        "which",
        lambda n: f"/bin/{n}" if n in installed else None if n == "claude" else real_which(n),
    )
    ran: list[list[str]] = []

    def fake_run(argv):
        ran.append(argv)
        if argv[:3] == ["pi", "mcp", "add"]:  # what `pi mcp add` would write
            path = home / ".pi" / "agent" / "mcp.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"mcpServers": {"jarvis": {}}}))
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr(agents, "_run", fake_run)
    monkeypatch.setattr(agents.connect, "__defaults__", (False, fake_run, None))
    path = home / ".config" / "jarvis" / "config.toml"
    s.init(path, "America/Toronto")
    return home, path, tmp_path


def failing(path):
    return {c["check"]: c for c in doctor.run(path) if not c["ok"]}


def test_fresh_machine_reports_what_to_do(env):
    home, path, _ = env
    bad = failing(path)
    assert bad["agent:pi"]["auto"] == "connect"
    assert "user" in bad["kb:vault"] and "user" in bad["documents"]


def test_fix_does_everything_it_safely_can(env):
    home, path, tmp = env
    kb = tmp / "KnowHow"
    (kb / ".obsidian").mkdir(parents=True)  # the kb folder is the Obsidian vault
    records = tmp / "iCloud" / "Records"
    records.parent.mkdir()
    st.configure(path, kb_root=str(kb), records=str(records), create_vault=True)
    s.add(path, "publish.blog", "writeas", "write.as", {"collection": "mine"})

    result = doctor.fix(path, home=home)
    assert {f["check"] for f in result["fixed"]} >= {"agent:pi", "documents", "kb:obsidian"}
    assert (records / "Inbox").is_dir()
    daily = json.loads((kb / ".obsidian" / "daily-notes.json").read_text())
    assert daily == {
        "folder": "personal/journal",
        "format": "YYYY-MM-DD",
        "template": "personal/templates/journal",
    }
    assert json.loads((kb / ".obsidian" / "templates.json").read_text()) == {
        "folder": "personal/templates"
    }
    # only the login is left, and only the user can do it
    assert [c["check"] for c in result["remaining"]] == ["blog:publish.blog"]
    assert "jarvis setup login publish.blog" in result["remaining"][0]["user"]


def test_existing_obsidian_settings_are_kept(env):
    home, path, tmp = env
    kb = tmp / "kb"
    (kb / "personal" / ".obsidian").mkdir(parents=True)  # the vault is its own Obsidian vault
    (kb / "personal" / ".obsidian" / "templates.json").write_text('{"folder": "Mine"}')
    st.configure(path, kb_root=str(kb), create_vault=True)
    assert st.current(path)["kb"]["vault"]["exists"]
    doctor.fix(path, home=home)
    obsidian = kb / "personal" / ".obsidian"
    assert json.loads((obsidian / "templates.json").read_text()) == {"folder": "Mine"}
    assert json.loads((obsidian / "daily-notes.json").read_text())["folder"] == "journal"


def test_broken_router_and_moved_pointer_are_repaired(env):
    home, path, tmp = env
    kb = tmp / "kb"
    st.configure(path, kb_root=str(kb), create_vault=True)
    router = kb / "CLAUDE.md"
    router.unlink()
    router.symlink_to(tmp / "gone" / "jarvis" / "_kb" / "templates" / "root" / "CLAUDE.md")
    claude_md = home / ".claude" / "CLAUDE.md"
    claude_md.write_text(claude_md.read_text().replace(str(kb), "/somewhere/else"))
    bad = failing(path)
    assert {"kb:router", "kb:pointer"} <= set(bad)
    doctor.fix(path, home=home)
    assert not {"kb:router", "kb:pointer"} & set(failing(path))


def test_missing_tools_give_an_install_command(env, monkeypatch):
    monkeypatch.setattr(
        doctor.shutil, "which", lambda n: None if n in ("pdftotext", "pandoc") else f"/bin/{n}"
    )
    [check] = doctor.check_tools()
    assert not check["ok"] and check["run"] == "brew install poppler pandoc"


def test_settings_and_configure_tools_carry_problems_and_fixes(env):
    home, path, tmp = env
    srv = build(Jarvis(load(path)))
    out = asyncio.run(srv.call_tool("settings", {})).structured_content
    assert any(p["check"] == "agent:pi" for p in out["problems"])
    records = tmp / "Docs" / "Records"
    records.parent.mkdir()
    out = asyncio.run(
        srv.call_tool("configure", {"records": str(records), "fix": True})
    ).structured_content
    assert (records / "Inbox").is_dir()
    assert any(f["check"] == "agent:pi" and f["ok"] for f in out["fixed"])
    assert "to_run" in out


def test_a_synced_copy_of_the_router_is_fine_and_an_old_one_is_updated(env):
    """The whole kb folder as one Obsidian Sync vault: the router arrives as a plain copy."""
    home, path, tmp = env
    kb = tmp / "kb"
    st.configure(path, kb_root=str(kb), create_vault=True)
    router = kb / "CLAUDE.md"
    current = doctor.router_template().read_text()
    router.unlink()
    router.write_text(current)
    assert "kb:router" not in failing(path)
    assert "current copy" in next(c for c in doctor.run(path) if c["check"] == "kb:router")["detail"]

    router.write_text("# an older router\n")
    bad = failing(path)["kb:router"]
    assert bad["auto"] == "router" and "older" in bad["detail"]
    result = doctor.fix(path, home=home)
    fixed = next(f for f in result["fixed"] if f["check"] == "kb:router")
    assert router.read_text() == current and not router.is_symlink()
    assert Path(fixed["backup"]).read_text() == "# an older router\n"
    assert "kb:router" not in failing(path)


def test_a_router_that_isnt_ours_is_left_alone(env):
    home, path, tmp = env
    kb = tmp / "kb"
    st.configure(path, kb_root=str(kb), create_vault=True)
    router = kb / "CLAUDE.md"
    router.unlink()
    (tmp / "mine.md").write_text("mine\n")
    router.symlink_to(tmp / "mine.md")
    assert failing(path)["kb:router"]["auto"] == "kb"
    assert doctor.fix_router(st.current(path)) == {"ok": False}
    assert (tmp / "mine.md").read_text() == "mine\n"


def test_same_path_ignores_how_the_kb_is_reached(tmp_path):
    real = tmp_path / "KnowHow"
    real.mkdir()
    (tmp_path / "link").symlink_to(real)
    assert doctor.same_path(tmp_path / "link", real)
    assert not doctor.same_path(tmp_path / "other", real)
