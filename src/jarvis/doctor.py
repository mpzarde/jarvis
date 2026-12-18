"""Check everything Jarvis needs on this machine, and fix what can be fixed safely.

Each check returns {"check", "ok", "detail"} and, when not ok, one fix:
- "auto": Jarvis can do it (`jarvis setup doctor --fix`, or `configure` with
  fix=true): connect an agent, repair the kb router or pointer, create the
  documents folders, set Obsidian's template and daily-note folders.
- "run": a command to run in a terminal; installs that take a while
  (`brew install ...`). `doctor --fix` runs them; the MCP tool hands them back.
- "user": only the user can do it (a login; a choice the configure skill asks).

Nothing is deleted: existing Obsidian settings are kept, and the kb setup only
adds files. The one overwrite is a plain-file copy of the kb router that is out of
date (Obsidian Sync carries the router as a copy, since it doesn't keep symlinks):
it's updated in place after a backup beside it.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

from . import agents
from . import settings as settings_mod
from .config import load

POINTER_MARKER = "<!-- kb-pointer:root -->"


def _home() -> Path:
    return Path.home()


def _check(name: str, ok: bool, detail: str, **fix: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {"check": name, "ok": ok, "detail": detail}
    if not ok and fix:
        entry.update(fix)
    return entry


# ----- prerequisites ---------------------------------------------------------------


TOOLS = (  # (command, brew package, apt package, what it's for)
    ("perl", "perl", "perl", "fills in kb templates (required)"),
    ("pdftotext", "poppler", "poppler-utils", "reads PDFs and scans for documents and ingest"),
    ("pandoc", "pandoc", "pandoc", "converts Word, EPUB and web pages for ingest"),
)


def _install_command(packages: list[str]) -> str | None:
    if shutil.which("brew"):
        return "brew install " + " ".join(packages)
    if shutil.which("apt-get"):
        return "sudo apt-get install -y " + " ".join(packages)
    return None


def check_tools() -> list[dict[str, Any]]:
    missing = [t for t in TOOLS if not shutil.which(t[0])]
    if not missing:
        return [_check("tools", True, "perl, pdftotext and pandoc are installed")]
    brew = shutil.which("brew") is not None
    packages = [t[1] if brew else t[2] for t in missing]
    command = _install_command(packages)
    detail = "missing: " + "; ".join(f"{t[0]} ({t[3]})" for t in missing)
    if command:
        return [_check("tools", False, detail, run=command)]
    return [_check("tools", False, detail, user=f"install {', '.join(packages)}")]


# ----- agents ------------------------------------------------------------------------


def _connected(name: str, home: Path) -> bool:
    if name == "claude":
        if agents.plugin_installed(home):
            return True
        return (home / ".claude" / "skills" / "jarvis").is_symlink()
    if name == "pi":
        try:
            data = json.loads((home / ".pi" / "agent" / "mcp.json").read_text())
        except (OSError, ValueError):
            return False
        return agents.SERVER_NAME in (data.get("mcpServers") or data.get("servers") or data)
    try:
        data = json.loads(agents.desktop_config_path(home).read_text())
    except (OSError, ValueError):
        return False
    return agents.SERVER_NAME in data.get("mcpServers", {})


def check_agents(home: Path | None = None) -> list[dict[str, Any]]:
    home = home or _home()
    out = []
    for agent in agents.detect(home):
        ok = _connected(agent.name, home)
        detail = "connected" if ok else "installed, Jarvis not connected"
        out.append(_check(f"agent:{agent.name}", ok, f"{agent.label}: {detail}", auto="connect"))
    return out


# ----- knowledge base ----------------------------------------------------------------


def _pointer_root(home: Path) -> str | None:
    try:
        text = (home / ".claude" / "CLAUDE.md").read_text()
    except OSError:
        return None
    if POINTER_MARKER not in text:
        return None
    for line in text.split(POINTER_MARKER, 1)[1].splitlines():
        if line.startswith("My knowledge base is at "):
            return line.removeprefix("My knowledge base is at ").split(": ", 1)[0]
    return None


def same_path(a: Path, b: Path) -> bool:
    """Whether two paths name the same place, whatever their case on a case-insensitive
    disk (macOS: ~/Documents/knowhow is ~/Documents/KnowHow)."""
    a, b = a.expanduser(), b.expanduser()
    if a == b:
        return True
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def router_template() -> Path:
    return settings_mod.kb_tooling() / "templates" / "root" / "CLAUDE.md"


def router_state(router: Path) -> str:
    """The kb root's CLAUDE.md: "linked" (a link to Jarvis's router), "copy" (a plain
    file matching it, as Obsidian Sync brings it), "outdated" (a plain file that
    differs), "missing", or "broken" (a dangling link, or a link to something else)."""
    if router.is_symlink():
        target_ok = router.exists() and router.resolve().as_posix().endswith(
            "templates/root/CLAUDE.md"
        )
        return "linked" if target_ok else "broken"
    if not router.exists():
        return "missing"
    template = router_template()
    if template.is_file() and router.read_bytes() == template.read_bytes():
        return "copy"
    return "outdated"


ROUTER_DETAIL = {
    "linked": "links to Jarvis's kb router",
    "copy": "is a current copy of Jarvis's kb router",
    "outdated": "is a copy of an older kb router",
    "missing": "is missing",
    "broken": "is a broken link, or a link to something else",
}


def fix_router(found: dict[str, Any]) -> dict[str, Any]:
    """Bring a plain-file router up to date: back it up beside itself, then write the
    current router over it. Leaves anything but an outdated copy alone."""
    router = Path(found["kb"]["root"]["path"]) / "CLAUDE.md"
    if router_state(router) != "outdated":
        return {"ok": router_state(router) in ("linked", "copy")}
    backup = router.with_name(f"CLAUDE.md.bak-{datetime.now():%Y%m%d%H%M%S}")
    shutil.copy2(router, backup)
    router.write_bytes(router_template().read_bytes())
    return {"ok": True, "updated": str(router), "backup": str(backup)}


def _obsidian_vault(root: Path, vault: Path) -> Path | None:
    """The Obsidian vault holding the personal vault: itself, or the kb folder."""
    for candidate in (vault, root):
        if (candidate / ".obsidian").is_dir():
            return candidate
    return None


OBSIDIAN_FILES = {
    "templates.json": lambda prefix: {"folder": f"{prefix}templates"},
    "daily-notes.json": lambda prefix: {
        "folder": f"{prefix}journal",
        "format": "YYYY-MM-DD",
        "template": f"{prefix}templates/journal",
    },
}


def check_kb(found: dict[str, Any], home: Path | None = None) -> list[dict[str, Any]]:
    home = home or _home()
    kb = found["kb"]
    root = Path(kb["root"]["path"])
    vault = Path(kb["vault"]["path"])
    out = []
    if not root.is_dir() or not kb["vault"]["exists"]:
        out.append(
            _check(
                "kb:vault",
                False,
                f"no vault at {vault}",
                user="ask where the knowledge base is (configure skill); "
                "then configure with create_vault=true",
            )
        )
        return out
    out.append(_check("kb:vault", True, f"vault at {vault}"))

    router = root / "CLAUDE.md"
    # A working link to a Jarvis kb router (installed copy or a checkout) will do, and so
    # will a plain copy of the current one: Obsidian Sync carries the router as a copy
    # when the whole kb folder is one synced vault.
    state = router_state(router)
    fixer = "router" if state == "outdated" else "kb"
    out.append(
        _check("kb:router", state in ("linked", "copy"), f"{router} {ROUTER_DETAIL[state]}", auto=fixer)
    )

    pointer = _pointer_root(home)
    ok = pointer is not None and same_path(Path(pointer), root)
    detail = f"~/.claude/CLAUDE.md points at {pointer or 'nothing'}"
    out.append(_check("kb:pointer", ok, detail, auto="kb"))

    obsidian = _obsidian_vault(root, vault)
    if obsidian is not None:
        prefix = "" if obsidian == vault else f"{vault.relative_to(obsidian).as_posix()}/"
        missing = [n for n in OBSIDIAN_FILES if not (obsidian / ".obsidian" / n).exists()]
        out.append(
            _check(
                "kb:obsidian",
                not missing,
                f"Obsidian templates folder {prefix}templates, daily notes in {prefix}journal"
                if not missing
                else f"Obsidian has no {', '.join(missing)} settings yet",
                auto="obsidian",
            )
        )
    return out


def fix_obsidian(found: dict[str, Any]) -> list[str]:
    """Write Obsidian's Templates and Daily notes settings if it has none (never overwrite)."""
    root = Path(found["kb"]["root"]["path"])
    vault = Path(found["kb"]["vault"]["path"])
    obsidian = _obsidian_vault(root, vault)
    if obsidian is None:
        return []
    prefix = "" if obsidian == vault else f"{vault.relative_to(obsidian).as_posix()}/"
    written = []
    for name, make in OBSIDIAN_FILES.items():
        path = obsidian / ".obsidian" / name
        if not path.exists():
            path.write_text(json.dumps(make(prefix), indent=2) + "\n")
            written.append(str(path))
    return written


# ----- documents ---------------------------------------------------------------------


def check_documents(found: dict[str, Any]) -> list[dict[str, Any]]:
    root = Path(found["documents"]["root"]["path"])
    inbox = root / "Inbox"
    if found["documents"]["root"]["from"] == "default" and not root.is_dir():
        return [
            _check(
                "documents",
                False,
                f"documents folder not chosen (default {root})",
                user="ask where documents are filed (configure skill)",
            )
        ]
    if not root.parent.is_dir():
        return [
            _check(
                "documents",
                False,
                f"{root.parent} doesn't exist (is iCloud Drive on?)",
                user="turn on iCloud Drive, or choose another documents folder",
            )
        ]
    ok = inbox.is_dir()
    return [_check("documents", ok, f"{inbox} exists" if ok else f"no {inbox}", auto="folders")]


# ----- blogs -------------------------------------------------------------------------


def check_blogs(found: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for blog in found["blogs"]:
        name = blog["destination"]
        out.append(
            _check(
                f"blog:{name}",
                blog["logged_in"],
                f"{name} ({blog['blog']}) "
                + ("logged in" if blog["logged_in"] else "not logged in"),
                user=f"run in a terminal: jarvis setup login {name}",
            )
        )
    return out


# ----- all ---------------------------------------------------------------------------


def run(path: Path, home: Path | None = None) -> list[dict[str, Any]]:
    found = settings_mod.current(path)
    load(path)  # a broken config is reported by current() already raising
    return [
        *check_tools(),
        *check_agents(home),
        *check_kb(found, home),
        *check_documents(found),
        *check_blogs(found),
    ]


def fix(path: Path, run_commands: bool = False, home: Path | None = None) -> dict[str, Any]:
    """Apply every automatic fix. With run_commands, also run install commands
    (only from a terminal: they can take minutes)."""
    checks = run(path, home)
    found = settings_mod.current(path)
    done: list[dict[str, Any]] = []
    kb_fixed = False
    for c in checks:
        if c["ok"]:
            continue
        kind = c.get("auto")
        if kind == "connect":
            result = agents.connect(c["check"].split(":", 1)[1], home=home)
            done.append({"check": c["check"], "ok": result["ok"], "result": result.get("mcp")})
        elif kind == "kb" and not kb_fixed:
            kb_fixed = True
            result = settings_mod.create_kb_vault(path)
            done.append({"check": "kb", "ok": result["ok"]})
        elif kind == "kb":
            continue
        elif kind == "router":
            done.append({"check": c["check"], **fix_router(found)})
        elif kind == "folders":
            inbox = Path(found["documents"]["root"]["path"]) / "Inbox"
            inbox.mkdir(parents=True, exist_ok=True)
            done.append({"check": c["check"], "ok": True, "created": str(inbox)})
        elif kind == "obsidian":
            done.append({"check": c["check"], "ok": True, "written": fix_obsidian(found)})
        elif c.get("run") and run_commands:
            proc = subprocess.run(c["run"], shell=True, check=False)  # noqa: S602 - our own command
            done.append({"check": c["check"], "ok": proc.returncode == 0, "ran": c["run"]})
    remaining = [c for c in run(path, home) if not c["ok"]]
    return {"ok": not remaining, "fixed": done, "remaining": remaining}


def summary(checks: list[dict[str, Any]]) -> str:
    lines = []
    for c in checks:
        mark = "ok " if c["ok"] else "-- "
        line = f"{mark} {c['check']:<22} {c['detail']}"
        if not c["ok"]:
            how = c.get("run") or c.get("user") or ""
            if not how and c.get("auto"):
                how = "jarvis setup doctor --fix"
            if how:
                line += f"\n{'':26}fix: {how}"
        lines.append(line)
    return "\n".join(lines)
