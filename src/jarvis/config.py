"""Load and validate ~/.config/jarvis/config.toml.

Layout (see config.example.toml):
    timezone, state_dir           top-level settings
    [accounts.<name>]             logins, shared by providers
    [<category>.<name>]           providers, e.g. [publish.blog]
    [kb]                          the knowledge base: root, vault
    [documents]                   where documents are filed: root, areas

Sections and settings from the older server (mail, deliver, workflow, mode, ...)
still load: they are ignored and listed in `Config.retired`.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .categories import CATEGORIES, RETIRED_CATEGORIES
from .secrets import SECRET_KEYS, is_ref, load_dotenv

CONFIG_ENV = "JARVIS_CONFIG"
DEFAULT_CONFIG = Path("~/.config/jarvis/config.toml")
DEFAULT_STATE = Path("~/.local/share/jarvis")
SETTINGS = {"timezone", "state_dir"}
RETIRED_SETTINGS = {"mode", "skills_dir", "gather_timeout"}
RETIRED_TABLES = {"deliver", "workflow"}
# Settings tables the skills read through the `settings` tool: {table: {key: kind}}
SETTING_TABLES = {
    "kb": {"root": "path", "vault": "text"},
    "documents": {"root": "path", "areas": "list"},
}


class ConfigError(Exception):
    def __init__(self, path: Path, problems: list[str]):
        self.problems = problems
        super().__init__(f"{path}:\n  - " + "\n  - ".join(problems))


@dataclass
class ProviderSpec:
    category: str
    name: str
    type: str
    options: dict[str, Any]
    account: dict[str, Any] = field(default_factory=dict)
    enabled: bool = True

    @property
    def full_name(self) -> str:
        return f"{self.category}.{self.name}"


@dataclass
class Config:
    path: Path
    timezone: str | None = None
    state_dir: Path = DEFAULT_STATE.expanduser()
    providers: list[ProviderSpec] = field(default_factory=list)
    retired: list[str] = field(default_factory=list)  # ignored entries, for removal
    # [kb] and [documents] as written; defaults are filled in by settings.py
    tables: dict[str, dict[str, Any]] = field(default_factory=dict)


def default_path() -> Path:
    return Path(os.environ.get(CONFIG_ENV, DEFAULT_CONFIG)).expanduser()


def _secret_problems(where: str, table: dict[str, Any]) -> list[str]:
    problems = []
    for key, value in table.items():
        if isinstance(value, dict):
            problems += _secret_problems(f"{where}.{key}", value)
        elif key in SECRET_KEYS and not is_ref(value):
            problems.append(
                f"{where}.{key} must be a reference (keychain:<service>/<name> or env:<NAME>),"
                " never the secret itself"
            )
    return problems


def _table_problems(name: str, value: Any) -> list[str]:
    if not isinstance(value, dict):
        return [f"[{name}] must be a table"]
    kinds = SETTING_TABLES[name]
    problems = []
    for key, item in value.items():
        kind = kinds.get(key)
        if kind is None:
            problems.append(f"[{name}] unknown key {key!r} (known: {', '.join(kinds)})")
        elif kind == "list" and not (
            isinstance(item, list) and item and all(isinstance(x, str) and x for x in item)
        ):
            problems.append(f"[{name}] {key} must be a list of names")
        elif kind != "list" and not (isinstance(item, str) and item.strip()):
            problems.append(f"[{name}] {key} must be text")
    return problems


def parse(data: dict[str, Any], path: Path) -> Config:
    problems: list[str] = []
    cfg = Config(path=path)

    accounts = data.get("accounts", {})
    for key, value in data.items():
        if key in SETTINGS or key == "accounts" or key in CATEGORIES:
            continue
        if key in SETTING_TABLES:
            problems += _table_problems(key, value)
            if isinstance(value, dict):
                cfg.tables[key] = dict(value)
            continue
        if key in RETIRED_SETTINGS:
            cfg.retired.append(key)
        elif key in (*RETIRED_CATEGORIES, *RETIRED_TABLES) and isinstance(value, dict):
            cfg.retired += [f"{key}.{name}" for name in value]
        else:
            hint = "a category" if isinstance(value, dict) else "a setting"
            problems.append(f"unknown {hint} {key!r}")

    cfg.timezone = data.get("timezone")
    if "state_dir" in data:
        cfg.state_dir = Path(data["state_dir"]).expanduser()

    problems += _secret_problems("accounts", accounts)

    for category in CATEGORIES:
        for name, options in data.get(category, {}).items():
            where = f"{category}.{name}"
            if not isinstance(options, dict):
                problems.append(f"[{where}] must be a table")
                continue
            options = dict(options)
            problems += _secret_problems(where, options)
            ptype = options.pop("type", None)
            if not ptype:
                problems.append(f"[{where}] needs a 'type'")
                continue
            account: dict[str, Any] = {}
            account_name = options.pop("account", None)
            if account_name is not None:
                if account_name not in accounts:
                    problems.append(f"[{where}] uses unknown account {account_name!r}")
                else:
                    account = dict(accounts[account_name])
            enabled = bool(options.pop("enabled", True))
            cfg.providers.append(ProviderSpec(category, name, ptype, options, account, enabled))

    if problems:
        raise ConfigError(path, problems)
    return cfg


def load(path: Path | None = None) -> Config:
    path = (path or default_path()).expanduser()
    if not path.exists():
        raise ConfigError(path, ["config file not found; create one with: jarvis setup init"])
    load_dotenv(path.parent / ".env")
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(path, [f"invalid TOML: {exc}"]) from exc
    return parse(data, path)
