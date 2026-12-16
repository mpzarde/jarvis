"""The user's settings that skills share: where the knowledge base and documents
live, and which blogs `publish` reaches.

`current` is what the `settings` tool returns: each value, whether it came from
the config or a default, whether the folder exists, and a question for each
thing still to settle. `configure` is the `configure` tool: it validates the
answers, writes them to the config (backed up, comments kept) and can create
the vault. Secrets never pass through here: a blog's token comes from
`jarvis setup login`, typed by the user in a terminal.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from . import secret_entry
from . import setup as setup_mod
from .config import ConfigError, load
from .configfile import ConfigFile
from .core import Jarvis

DEFAULT_KB_ROOT = "~/Documents/knowhow"
DEFAULT_VAULT = "personal"
DEFAULT_AREAS = [
    "Tax",
    "Home",
    "Car",
    "Health",
    "Insurance",
    "Money",
    "Work",
    "Legal",
    "ID",
    "Purchases",
    "Other",
]
VAULT_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
CLOUD_SYNCED = ("Library/Mobile Documents", "Library/CloudStorage")


class SettingsError(Exception):
    """A setting the user gave can't be used; the message says why."""


def default_records(home: Path | None = None) -> str:
    """The Records folder in iCloud Drive on this platform."""
    if sys.platform == "darwin":
        return "~/Library/Mobile Documents/com~apple~CloudDocs/Records"
    if sys.platform == "win32":
        return "~/iCloudDrive/Records"
    return "~/Records"  # no local iCloud Drive on Linux: the bridge reads it


def kb_tooling() -> Path:
    """The kb scripts and templates: inside the package, or <repo>/kb in a checkout."""
    here = Path(__file__).parent
    for candidate in (here / "_kb", here.parents[1] / "kb"):
        if (candidate / "bin" / "setup-kb.sh").is_file():
            return candidate
    return here / "_kb"


def _expand(value: str) -> Path:
    return Path(value).expanduser()


def _value(cfg, table: str, key: str, default: Any) -> dict[str, Any]:
    raw = cfg.tables.get(table, {}).get(key)
    return {"value": raw if raw is not None else default, "from": "config" if raw else "default"}


def current(path: Path) -> dict[str, Any]:
    """Every setting with where it came from, and what's still to ask."""
    cfg = load(path)
    kb_root = _value(cfg, "kb", "root", DEFAULT_KB_ROOT)
    vault = _value(cfg, "kb", "vault", DEFAULT_VAULT)
    records = _value(cfg, "documents", "root", default_records())
    areas = _value(cfg, "documents", "areas", DEFAULT_AREAS)

    root = _expand(kb_root["value"])
    vaults = (
        sorted(p.name for p in root.iterdir() if (p / "CLAUDE.md").is_file())
        if root.is_dir()
        else []
    )
    kb_root["path"] = str(root)
    kb_root["exists"] = root.is_dir()
    vault["path"] = str(root / vault["value"])
    vault["exists"] = vault["value"] in vaults
    records["path"] = str(_expand(records["value"]))
    records["exists"] = _expand(records["value"]).is_dir()

    jarvis = Jarvis(cfg)
    env_path = path.expanduser().parent / ".env"
    blogs = []
    for row in jarvis.providers(check=False):
        spec = next(p for p in cfg.providers if p.full_name == row["name"])
        options = {**spec.account, **spec.options}
        token = options.get("token")
        blogs.append(
            {
                "destination": row["name"],
                "type": row["type"],
                "status": row["status"],
                "blog": options.get("collection"),
                "site": options.get("site"),
                "logged_in": bool(token) and secret_entry.is_set(str(token), env_path),
            }
        )

    to_ask = []
    if kb_root["from"] == "default" and not kb_root["exists"]:
        to_ask.append(
            {
                "setting": "kb_root",
                "question": "Where should your knowledge base live? (default "
                f"{DEFAULT_KB_ROOT}; not in an iCloud-synced folder, it uses Obsidian Sync)",
            }
        )
    if not vault["exists"]:
        to_ask.append(
            {
                "setting": "vault",
                "question": "What's your personal vault called, and should I create it? "
                f"(default {DEFAULT_VAULT!r}; it holds the wiki, journal/ and projects/)",
            }
        )
    if records["from"] == "default":
        to_ask.append(
            {
                "setting": "records",
                "question": "Where should documents be filed? (default: Records in iCloud "
                f"Drive, {records['path']})",
            }
        )
    if areas["from"] == "default":
        to_ask.append(
            {
                "setting": "areas",
                "question": "Which areas should documents be sorted into? "
                f"(default: {', '.join(DEFAULT_AREAS)})",
            }
        )
    if not blogs:
        to_ask.append(
            {
                "setting": "blog",
                "question": "Do you have a write.as (or WriteFreely) blog to publish to? "
                "What's its alias, the part after write.as/?",
            }
        )
    for blog in blogs:
        if not blog["logged_in"]:
            to_ask.append(
                {
                    "setting": "login",
                    "question": f"Run `jarvis setup login {blog['destination']}` in a "
                    "terminal to log in (in Claude Code: ! jarvis setup login "
                    f"{blog['destination']}). The password never goes through the chat.",
                }
            )
    return {
        "config": str(path.expanduser()),
        "kb": {"root": kb_root, "vault": vault, "vaults": vaults},
        "documents": {"root": records, "areas": areas},
        "blogs": blogs,
        "to_ask": to_ask,
    }


# ----- writing ---------------------------------------------------------------------


def _check_kb_root(value: str) -> str:
    path = _expand(value)
    if not path.is_absolute():
        raise SettingsError(f"kb_root must be a full path or start with ~, got {value!r}")
    text = str(path)
    if any(part in text for part in CLOUD_SYNCED):
        raise SettingsError(
            "the knowledge base can't be in an iCloud or cloud-synced folder "
            "(it fights Obsidian Sync); pick another folder"
        )
    return value


def _check_records(value: str) -> str:
    if not _expand(value).is_absolute():
        raise SettingsError(f"records must be a full path or start with ~, got {value!r}")
    return value


def _check_vault(value: str) -> str:
    if not VAULT_NAME.match(value):
        raise SettingsError(f"vault name must be lowercase-kebab-case, got {value!r}")
    return value


def _check_areas(value: list[str]) -> list[str]:
    areas = [a.strip() for a in value if a and a.strip()]
    if not areas:
        raise SettingsError("areas must name at least one area")
    bad = [a for a in areas if "/" in a or "\\" in a or a.startswith(".")]
    if bad:
        raise SettingsError(f"area names can't contain slashes or start with a dot: {bad}")
    return areas


def configure(
    path: Path,
    *,
    kb_root: str | None = None,
    vault: str | None = None,
    records: str | None = None,
    areas: list[str] | None = None,
    blog: str | None = None,
    blog_name: str | None = None,
    blog_site: str | None = None,
    blog_url: str | None = None,
    create_vault: bool = False,
) -> dict[str, Any]:
    """Save the user's answers. Only the values given change."""
    path = path.expanduser()
    if not path.exists():
        setup_mod.init(path)
    try:
        kb = {
            "root": _check_kb_root(kb_root) if kb_root else None,
            "vault": _check_vault(vault) if vault else None,
        }
        documents = {
            "root": _check_records(records) if records else None,
            "areas": _check_areas(areas) if areas is not None else None,
        }
    except SettingsError as exc:
        return {"ok": False, "error": str(exc)}

    changed: list[str] = []
    cf = ConfigFile(path)
    for table, values in (("kb", kb), ("documents", documents)):
        given = {k: v for k, v in values.items() if v is not None}
        if given:
            cf.set_table(table, given)
            changed += [f"{table}.{k}" for k in given]
    backup = None
    if changed:
        try:
            backup = cf.save()
        except ConfigError as exc:
            return {"ok": False, "error": str(exc)}

    result: dict[str, Any] = {"ok": True, "changed": changed}
    if backup:
        result["backup"] = str(backup)

    if blog:
        result["blog"] = _configure_blog(path, blog, blog_name, blog_site, blog_url)
        if not result["blog"].get("ok", True):
            result["ok"] = False

    if create_vault:
        result["vault"] = create_kb_vault(path)
        if not result["vault"]["ok"]:
            result["ok"] = False

    result["settings"] = current(path)
    return result


def _configure_blog(
    path: Path, alias: str, name: str | None, site: str | None, blog_url: str | None
) -> dict[str, Any]:
    instance = f"publish.{name or 'blog'}"
    sets = {"collection": alias}
    if site:
        sets["site"] = site
    if blog_url:
        sets["blog_url"] = blog_url
    try:
        if ConfigFile(path).provider(instance) is None:
            preset = "write.as" if not site or "write.as" in site else "writefreely"
            setup_mod.add(path, instance, "writeas", preset, sets)
            status = "added"
        else:
            setup_mod.set_options(path, instance, sets)
            status = "updated"
    except (setup_mod.SetupError, ValueError) as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "destination": instance,
        "status": status,
        "tell_user": (
            f"To log in, run this in a terminal: jarvis setup login {instance} "
            f"(in Claude Code: ! jarvis setup login {instance}). It asks for your user "
            "name and password and keeps only an access token in your keychain."
        ),
    }


def create_kb_vault(path: Path, name: str | None = None) -> dict[str, Any]:
    """Create the vault (or add files it's missing) with the bundled setup-kb.sh."""
    cfg = load(path.expanduser())
    root = cfg.tables.get("kb", {}).get("root", DEFAULT_KB_ROOT)
    vault = name or cfg.tables.get("kb", {}).get("vault", DEFAULT_VAULT)
    script = kb_tooling() / "bin" / "setup-kb.sh"
    if not script.is_file():
        return {"ok": False, "error": f"kb tooling not found at {script.parent.parent}"}
    if sys.platform == "win32":
        return {"ok": False, "error": "setup-kb.sh needs bash: run it in WSL or Git Bash"}
    env = {**os.environ, "KB_ROOT": str(_expand(root))}
    proc = subprocess.run(
        ["bash", str(script), vault],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    output = re.sub(r"\x1b\[[0-9;]*m", "", (proc.stdout + proc.stderr)).strip()
    return {
        "ok": proc.returncode == 0,
        "vault": str(_expand(root) / vault),
        "output": output[-2000:],
    }
