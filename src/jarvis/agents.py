"""Connect Jarvis to coding agents: install its skills and register its MCP server.

Each agent is registered through its own CLI (`<agent> mcp add`), never by editing
its config files. Skills are symlinked from the installed package, so upgrading
Jarvis updates them. A skill folder that isn't ours is never overwritten.
"""

from __future__ import annotations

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
DESCRIPTION = "Your mail, calendars, to-dos, notes, messages and Jarvis's memory"


@dataclass(frozen=True)
class Agent:
    name: str
    label: str
    binary: str
    skills_dir: str  # ~ is expanded at use
    add: tuple[str, ...]  # command before "-- <jarvis serve>"
    get: tuple[str, ...] | None  # exits 0 if already registered; None: add replaces
    # Unattended runs (`jarvis run`): <headless> [<model_flag> MODEL] PROMPT <headless_tail>
    headless: tuple[str, ...] = ()
    model_flag: str = "--model"
    headless_tail: tuple[str, ...] = ()

    @property
    def skills_path(self) -> Path:
        return Path(self.skills_dir).expanduser()


AGENTS: dict[str, Agent] = {
    a.name: a
    for a in (
        Agent(
            "claude",
            "Claude Code",
            "claude",
            "~/.claude/skills",
            ("claude", "mcp", "add", "--scope", "user", SERVER_NAME),
            ("claude", "mcp", "get", SERVER_NAME),
            headless=("claude", "-p"),
            # Unattended, nobody can approve a tool call: allow Jarvis's tools only.
            headless_tail=("--allowedTools", f"mcp__{SERVER_NAME}"),
        ),
        Agent(
            "codex",
            "Codex",
            "codex",
            "~/.agents/skills",
            ("codex", "mcp", "add", SERVER_NAME),
            ("codex", "mcp", "get", SERVER_NAME),
            headless=("codex", "exec"),
            model_flag="-m",
        ),
        Agent(
            "pi",
            "pi",
            "pi",
            "~/.agents/skills",
            # pi hides MCP tools behind its codemode scripting tool by default; small
            # models then fall back to shelling out. Jarvis's few tools go direct.
            (
                "pi",
                "mcp",
                "add",
                SERVER_NAME,
                "--exposure",
                "direct",
                "--description",
                DESCRIPTION,
            ),
            None,
            headless=("pi", "-p"),
        ),
    )
}

Runner = Callable[[list[str]], subprocess.CompletedProcess]


def _run(argv: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=60, check=False)


def detect() -> list[Agent]:
    return [a for a in AGENTS.values() if shutil.which(a.binary)]


def headless_command(name: str, prompt: str, model: str | None = None) -> list[str]:
    """The command that runs an agent once, unattended, with a prompt."""
    agent = AGENTS[name]
    exe = shutil.which(agent.binary) or agent.binary
    argv = [exe, *agent.headless[1:]]
    if model:
        argv += [agent.model_flag, model]
    return [*argv, prompt, *agent.headless_tail]


def jarvis_executable() -> str:
    exe = shutil.which("jarvis") or sys.argv[0]
    return str(Path(exe).absolute())


def serve_command() -> list[str]:
    """How an agent starts the server: the installed `jarvis`, plus the config if not default."""
    command = [jarvis_executable(), "serve"]
    if os.environ.get(CONFIG_ENV):
        command[1:1] = ["--config", str(Path(os.environ[CONFIG_ENV]).expanduser().absolute())]
    return command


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
    return results


def _ours(link: Path, skill: Path) -> bool:
    """A link we made earlier (points at a Jarvis skill of the same name) or a broken link."""
    if not link.exists():
        return True
    pointed = link.resolve()
    return pointed == skill.resolve() or (
        pointed.name == skill.name
        and pointed.parent.name in ("_skills", "skills")
        and (pointed / "SKILL.md").read_text().startswith(f"---\nname: {skill.name}")
    )


def register_mcp(agent: Agent, run: Runner = _run) -> dict[str, Any]:
    if agent.get is not None and run(list(agent.get)).returncode == 0:
        return {"ok": True, "status": "already registered"}
    argv = [*agent.add, "--", *serve_command()]
    proc = run(argv)
    if proc.returncode != 0:
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-400:], "command": argv}
    return {"ok": True, "status": "registered", "command": argv}


def connect(name: str, force: bool = False, run: Runner = _run) -> dict[str, Any]:
    agent = AGENTS.get(name)
    if agent is None:
        raise ValueError(f"unknown agent {name!r} (known: {', '.join(AGENTS)})")
    if not shutil.which(agent.binary):
        return {"agent": name, "ok": False, "error": f"{agent.binary} is not installed"}
    linked = link_skills(agent.skills_path, force)
    mcp = register_mcp(agent, run)
    ok = mcp["ok"] and all(s.get("ok") for s in linked)
    return {"agent": name, "label": agent.label, "ok": ok, "skills": linked, "mcp": mcp}
