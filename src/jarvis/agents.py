"""Connect Jarvis to agents: register its local MCP server and install its skills.

Each agent starts its own copy of the server (`jarvis serve`, stdio) when it
needs it; nothing runs in the background and nothing listens on a port.

- Claude Code: installs the Jarvis plugin, which brings both (`claude plugin
  marketplace add` + `claude plugin install`). If that fails: `claude mcp add`
  and skill links in ~/.claude/skills.
- Claude desktop app: an entry in claude_desktop_config.json (it has no CLI),
  which gives its chat the tools. Skills reach the app only through the user's
  claude.ai account, so `connect` also builds the plugin zip for the user to
  upload (Customize > Plugins) if they want.
- Connecting either Claude agent connects every Claude agent installed.
- pi: `pi mcp add`, and skill links in ~/.agents/skills.

Registration goes through an agent's own CLI where it has one. A file Jarvis
edits is backed up first, and an entry or skill that isn't Jarvis's is never
overwritten without --force (and then moved aside, not deleted).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from . import skills
from .config import CONFIG_ENV

SERVER_NAME = "jarvis"
PLUGIN = "jarvis@jarvis"
MARKETPLACE = "mpzarde/jarvis"  # the GitHub repo; a local checkout is used when run from one
DESCRIPTION = "Jarvis: publish finished posts to the user's blog"

Runner = Callable[[list[str]], subprocess.CompletedProcess]


@dataclass(frozen=True)
class Agent:
    name: str
    label: str
    binary: str | None  # on PATH; None: found by its app (Claude desktop)
    skills_dir: str | None  # ~ is expanded against home


AGENTS: dict[str, Agent] = {
    a.name: a
    for a in (
        Agent("claude", "Claude Code", "claude", "~/.claude/skills"),
        Agent("claude-desktop", "Claude desktop app", None, None),
        Agent("pi", "pi", "pi", "~/.agents/skills"),
    )
}


def _run(argv: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)


def _home(home: Path | None) -> Path:
    return home or Path.home()


def desktop_config_path(home: Path | None = None) -> Path:
    """Where the Claude desktop app keeps its MCP servers."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", _home(home) / "AppData" / "Roaming"))
        return base / "Claude" / "claude_desktop_config.json"
    if sys.platform == "darwin":
        return (
            _home(home)
            / "Library"
            / "Application Support"
            / "Claude"
            / "claude_desktop_config.json"
        )
    return _home(home) / ".config" / "Claude" / "claude_desktop_config.json"


def _desktop_installed(home: Path | None) -> bool:
    if sys.platform == "darwin":
        return any(
            p.is_dir()
            for p in (Path("/Applications/Claude.app"), _home(home) / "Applications" / "Claude.app")
        )
    return desktop_config_path(home).parent.is_dir()


CLAUDE_FAMILY = ("claude", "claude-desktop")


def expand(names: list[str], home: Path | None = None) -> list[str]:
    """Asking for one Claude agent means every installed one: they share the account."""
    out: list[str] = []
    for name in names:
        group = (
            [n for n in CLAUDE_FAMILY if n == name or installed(AGENTS[n], home)]
            if name in CLAUDE_FAMILY
            else [name]
        )
        out += [n for n in group if n not in out]
    return out


def installed(agent: Agent, home: Path | None = None) -> bool:
    if agent.binary is None:
        return _desktop_installed(home)
    return shutil.which(agent.binary) is not None


def detect(home: Path | None = None) -> list[Agent]:
    return [a for a in AGENTS.values() if installed(a, home)]


def jarvis_executable() -> str:
    exe = shutil.which("jarvis") or sys.argv[0]
    return str(Path(exe).absolute())


def serve_command() -> list[str]:
    """How an agent starts the server: the installed `jarvis` by full path (apps
    started from the Dock don't see ~/.local/bin), plus the config if not default."""
    command = [jarvis_executable(), "serve"]
    if os.environ.get(CONFIG_ENV):
        command[1:1] = ["--config", str(Path(os.environ[CONFIG_ENV]).expanduser().absolute())]
    return command


def _backup(path: Path) -> Path:
    backup = path.with_name(f"{path.name}.bak-{datetime.now():%Y%m%d%H%M%S%f}")
    shutil.copy2(path, backup)
    return backup


# ----- skills ---------------------------------------------------------------------


def _ours(link: Path, skill: Path) -> bool:
    """A link Jarvis made (to a Jarvis skill of the same name) or a broken link."""
    if not link.exists():
        return True
    pointed = link.resolve()
    return pointed == skill.resolve() or (
        pointed.name == skill.name
        and pointed.parent.name in ("_skills", "skills")
        and (pointed / "SKILL.md").is_file()
        and (pointed / "SKILL.md").read_text().startswith(f"---\nname: {skill.name}")
    )


def link_skills(target_dir: Path, force: bool = False) -> list[dict[str, Any]]:
    source_dir = skills.find_dir(None)
    if source_dir is None:
        raise RuntimeError("no bundled skills found")
    target_dir.mkdir(parents=True, exist_ok=True)
    results = []
    for skill in sorted(p for p in source_dir.iterdir() if (p / "SKILL.md").is_file()):
        target = target_dir / skill.name
        entry: dict[str, Any] = {"skill": skill.name, "path": str(target)}
        if target.is_symlink() and _ours(target, skill):
            target.unlink()  # our own link, or a broken one: re-point it
        elif target.exists() or target.is_symlink():
            if not force:
                entry.update(ok=False, error="a different skill with this name exists; use --force")
                results.append(entry)
                continue
            backup = target.with_name(f"{target.name}.bak-{datetime.now():%Y%m%d%H%M%S}")
            target.rename(backup)  # moved aside, never deleted
            entry["moved_aside"] = str(backup)
        target.symlink_to(skill.resolve(), target_is_directory=True)
        entry["ok"] = True
        results.append(entry)
    names = {p.name for p in source_dir.iterdir()}
    for link in sorted(target_dir.iterdir()):
        # A link to a Jarvis skill this version no longer has: ours, now broken.
        if not link.is_symlink() or link.name in names or link.exists():
            continue
        pointed = Path(os.readlink(link))
        if pointed.parent.name in ("_skills", "skills") and "jarvis" in pointed.parts:
            link.unlink()
            results.append({"skill": link.name, "ok": True, "removed": "no longer in Jarvis"})
    return results


# ----- per agent ------------------------------------------------------------------


def plugin_installed(home: Path | None = None) -> bool:
    """Whether Claude Code has the Jarvis plugin (which brings the server and skills)."""
    path = _home(home) / ".claude" / "plugins" / "installed_plugins.json"
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return False
    plugins = data.get("plugins", data) if isinstance(data, dict) else {}
    return any(str(key).split("@")[0] == SERVER_NAME for key in plugins)


def marketplace_source() -> str:
    """This checkout if Jarvis runs from one (it has the plugin manifest), else GitHub."""
    repo = skills.BUNDLED.parent
    return str(repo) if (repo / ".claude-plugin" / "marketplace.json").is_file() else MARKETPLACE


def install_plugin(run: Runner) -> dict[str, Any]:
    """Install the Jarvis plugin through Claude Code's own CLI."""
    steps = [
        ["claude", "plugin", "marketplace", "add", marketplace_source()],
        ["claude", "plugin", "install", PLUGIN],
    ]
    for argv in steps:
        proc = run(argv)
        out = (proc.stderr or proc.stdout or "").strip()
        if proc.returncode != 0 and "already" not in out.lower():
            return {"ok": False, "error": out[-400:] or f"{' '.join(argv)} failed"}
    return {"ok": True, "status": "plugin installed"}


def _connect_claude(force: bool, run: Runner, home: Path | None) -> dict[str, Any]:
    plugin_note = "The Jarvis plugin brings the server and every skill."
    if plugin_installed(home):
        return {
            "ok": True,
            "mcp": {"ok": True, "status": "through the Jarvis plugin"},
            "skills": [],
            "note": plugin_note + " Update it with: claude plugin update jarvis@jarvis",
        }
    plugin = install_plugin(run)
    if plugin["ok"]:
        return {
            "ok": True,
            "mcp": {"ok": True, "status": "plugin installed"},
            "skills": [],
            "note": plugin_note,
        }
    # No plugin: register the server and link the skills directly.
    if run(["claude", "mcp", "get", SERVER_NAME]).returncode == 0:
        mcp: dict[str, Any] = {"ok": True, "status": "already registered"}
    else:
        argv = ["claude", "mcp", "add", "--scope", "user", SERVER_NAME, "--", *serve_command()]
        proc = run(argv)
        mcp = (
            {"ok": True, "status": "registered", "command": argv}
            if proc.returncode == 0
            else {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-400:]}
        )
    linked = link_skills(_home(home) / ".claude" / "skills", force)
    return {
        "ok": mcp["ok"] and all(s.get("ok") for s in linked),
        "mcp": mcp,
        "skills": linked,
        "note": f"The plugin didn't install ({plugin['error'][:200]}); registered the "
        "server and linked the skills instead.",
    }


def _connect_pi(force: bool, run: Runner, home: Path | None) -> dict[str, Any]:
    # pi hides MCP tools behind its codemode tool by default; Jarvis's few go direct.
    argv = [
        "pi",
        "mcp",
        "add",
        SERVER_NAME,
        "--exposure",
        "direct",
        "--description",
        DESCRIPTION,
        "--",
        *serve_command(),
    ]
    proc = run(argv)  # add replaces an existing entry of the same name
    mcp = (
        {"ok": True, "status": "registered", "command": argv}
        if proc.returncode == 0
        else {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-400:]}
    )
    linked = link_skills(_home(home) / ".agents" / "skills", force)
    return {"ok": mcp["ok"] and all(s.get("ok") for s in linked), "mcp": mcp, "skills": linked}


def _connect_desktop(force: bool, home: Path | None) -> dict[str, Any]:
    path = desktop_config_path(home)
    entry = {"command": serve_command()[0], "args": serve_command()[1:]}
    try:
        data = json.loads(path.read_text()) if path.exists() else {}
    except ValueError:
        return {"ok": False, "error": f"{path} isn't valid JSON; left as is"}
    if not isinstance(data, dict):
        return {"ok": False, "error": f"{path} isn't a JSON object; left as is"}
    servers = data.setdefault("mcpServers", {})
    current = servers.get(SERVER_NAME)
    result: dict[str, Any] = {"config": str(path)}
    if current == entry:
        result["mcp"] = {"ok": True, "status": "already registered"}
    else:
        if current is not None and not force and "jarvis" not in json.dumps(current):
            return {
                "ok": False,
                "config": str(path),
                "error": f"{path} has a different '{SERVER_NAME}' server; use --force",
            }
        servers[SERVER_NAME] = entry
        if path.exists():
            result["backup"] = str(_backup(path))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n")
        result["mcp"] = {"ok": True, "status": "registered"}
    result.update(
        ok=True,
        skills=[],
        tell_user=(
            "Quit and reopen the Claude desktop app to load Jarvis's tools. For the "
            "skills there, upload the plugin zip (see below)."
        ),
    )
    return result


def connect(
    name: str, force: bool = False, run: Runner = _run, home: Path | None = None
) -> dict[str, Any]:
    agent = AGENTS.get(name)
    if agent is None:
        raise ValueError(f"unknown agent {name!r} (known: {', '.join(AGENTS)})")
    base = {"agent": name, "label": agent.label}
    if not installed(agent, home):
        return {**base, "ok": False, "error": f"{agent.label} is not installed"}
    if name == "claude":
        return {**base, **_connect_claude(force, run, home)}
    if name == "pi":
        return {**base, **_connect_pi(force, run, home)}
    return {**base, **_connect_desktop(force, home)}


def disconnect_hint(name: str) -> str:
    """How to undo `connect` (Jarvis doesn't remove registrations itself)."""
    return {
        "claude": "claude mcp remove --scope user jarvis (or /plugin uninstall jarvis@jarvis)",
        "claude-desktop": f"delete the 'jarvis' entry in {desktop_config_path()}",
        "pi": "pi mcp remove jarvis",
    }[name]
