"""Load and validate ~/.config/jarvis/config.toml.

Layout (see config.example.toml):
    mode, timezone, ...           top-level settings
    [accounts.<name>]             logins, shared by providers
    [<category>.<name>]           providers, e.g. [mail.gmail]
    [deliver.<name>]              where results go
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import schedule as schedule_mod
from .categories import CATEGORIES
from .secrets import SECRET_KEYS, is_ref, load_dotenv

CONFIG_ENV = "JARVIS_CONFIG"
DEFAULT_CONFIG = Path("~/.config/jarvis/config.toml")
DEFAULT_STATE = Path("~/.local/share/jarvis")
MODES = ("suggest", "act")
SETTINGS = {"mode", "timezone", "state_dir", "skills_dir", "gather_timeout"}
AGENT_NAMES = ("claude", "codex", "pi")  # agents.AGENTS; kept here to avoid an import cycle
WORKFLOW_KEYS = {
    "sources",
    "since",
    "until",
    "deliver",
    "schedule",
    "agent",
    "model",
    "skill",
    "only_if_new",
    "timeout",
}
WORKFLOW_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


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
class DeliverSpec:
    name: str
    to: list[str]  # "<category>.<provider>:<destination>"
    file: list[str]  # store providers, e.g. "store.local"


@dataclass
class WorkflowSpec:
    """Settings for a workflow such as the morning brief ([workflow.<name>])."""

    name: str
    sources: list[str]  # categories ("mail") or instances ("mail.gmail"); empty = all inputs
    since: str = "24h"  # or "last": since the last successful scheduled run
    until: str = "today"
    deliver: str | None = None
    schedule: schedule_mod.Schedule | None = None
    agent: str | None = None  # which agent `jarvis run` starts: claude, codex, pi
    model: str | None = None  # passed to the agent, e.g. a local model
    skill: str = ""  # default: the workflow's name
    only_if_new: bool = False  # `jarvis run` skips the agent when nothing new arrived
    timeout: float = 1800.0

    def __post_init__(self) -> None:
        self.skill = self.skill or self.name


@dataclass
class Config:
    path: Path
    mode: str = "suggest"
    timezone: str | None = None
    state_dir: Path = DEFAULT_STATE.expanduser()
    skills_dir: Path | None = None
    # Below the 60 s many agents allow a tool call, so a slow source is reported
    # as timed out instead of the whole call failing.
    gather_timeout: float = 45.0
    providers: list[ProviderSpec] = field(default_factory=list)
    deliver: dict[str, DeliverSpec] = field(default_factory=dict)
    workflows: dict[str, WorkflowSpec] = field(default_factory=dict)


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


def parse(data: dict[str, Any], path: Path) -> Config:
    problems: list[str] = []
    cfg = Config(path=path)

    accounts = data.get("accounts", {})
    deliver = data.get("deliver", {})
    for key, value in data.items():
        if key in SETTINGS or key in ("accounts", "deliver", "workflow"):
            continue
        if key in CATEGORIES:
            continue
        hint = "a category" if isinstance(value, dict) else "a setting"
        problems.append(f"unknown {hint} {key!r}")

    mode = os.environ.get("JARVIS_MODE") or data.get("mode", "suggest")
    if mode not in MODES:
        problems.append(f"mode must be one of {MODES}, got {mode!r}")
    cfg.mode = mode
    cfg.timezone = data.get("timezone")
    if "state_dir" in data:
        cfg.state_dir = Path(data["state_dir"]).expanduser()
    if "skills_dir" in data:
        cfg.skills_dir = Path(data["skills_dir"]).expanduser()
    cfg.gather_timeout = float(data.get("gather_timeout", cfg.gather_timeout))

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

    names = {p.full_name for p in cfg.providers}
    for name, spec in deliver.items():
        to = list(spec.get("to", []))
        file = list(spec.get("file", []))
        for target in to:
            provider, sep, dest = target.partition(":")
            if not sep or not dest:
                problems.append(
                    f"[deliver.{name}] target {target!r} must be <provider>:<destination>"
                )
            elif provider not in names:
                problems.append(f"[deliver.{name}] target {target!r} names unknown provider")
        for store in file:
            if store not in names or not store.startswith("store."):
                problems.append(f"[deliver.{name}] file {store!r} is not a store provider")
        cfg.deliver[name] = DeliverSpec(name, to, file)

    for name, spec in data.get("workflow", {}).items():
        where = f"[workflow.{name}]"
        sources = list(spec.get("sources", []))
        for source in sources:
            if source not in CATEGORIES and source not in names:
                problems.append(f"{where} source {source!r} is not a category or an instance")
        deliver_name = spec.get("deliver")
        if deliver_name and deliver_name not in cfg.deliver:
            problems.append(f"{where} deliver {deliver_name!r} is not a [deliver.*] entry")
        if not WORKFLOW_NAME.match(name):
            problems.append(f"{where} name must be lowercase letters, digits, - or _")
        unknown = set(spec) - WORKFLOW_KEYS
        if unknown:
            problems.append(f"{where} unknown keys {sorted(unknown)}")
        schedule = None
        if "schedule" in spec:
            try:
                schedule = schedule_mod.parse(dict(spec["schedule"]))
            except schedule_mod.ScheduleError as exc:
                problems.append(f"{where} schedule: {exc}")
            except (TypeError, ValueError):
                problems.append(f"{where} schedule must be a table")
        agent = spec.get("agent")
        if agent is not None and agent not in AGENT_NAMES:
            problems.append(f"{where} agent must be one of {AGENT_NAMES}, got {agent!r}")
        cfg.workflows[name] = WorkflowSpec(
            name,
            sources,
            spec.get("since", "24h"),
            spec.get("until", "today"),
            deliver_name,
            schedule=schedule,
            agent=agent,
            model=spec.get("model"),
            skill=spec.get("skill", ""),
            only_if_new=bool(spec.get("only_if_new", False)),
            timeout=float(spec.get("timeout", 1800)),
        )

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
