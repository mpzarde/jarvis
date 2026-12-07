"""`jarvis setup`: configure Jarvis by contract, driven by an agent or a person.

Every function returns JSON-friendly data with a `next` list of suggested
commands, so a small model can follow the loop: status -> add -> secret ->
discover -> check -> deliver -> mcp.
"""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path
from typing import Any

from . import agents, contract, jobs, registry, runs, secret_entry
from . import schedule as schedule_mod
from .categories import CATEGORIES, INPUT_CATEGORIES
from .config import ConfigError, load
from .configfile import ConfigFile
from .core import Jarvis
from .items import COMMAND_OUTPUT, ITEM_FORMAT


class SetupError(Exception):
    pass


def _env_path(path: Path) -> Path:
    return path.expanduser().parent / ".env"


def detect_timezone() -> str | None:
    if os.environ.get("TZ"):
        return os.environ["TZ"].lstrip(":")
    try:
        target = os.readlink("/etc/localtime")
    except OSError:
        return None
    _, sep, zone = target.partition("zoneinfo/")
    return zone if sep else None


# ----- reading -----------------------------------------------------------------


def types(category: str | None = None) -> dict[str, Any]:
    if category and category not in CATEGORIES:
        raise SetupError(f"unknown category {category!r} (known: {', '.join(CATEGORIES)})")
    out = [
        contract.describe(cls)
        for _, cls in sorted(registry.all_types().items())
        if category is None or category in cls.categories
    ]
    return {
        "categories": list(CATEGORIES),
        "types": out,
        "item_format": {"fields": ITEM_FORMAT, "command_output": COMMAND_OUTPUT},
    }


def status(path: Path, check: bool = False) -> dict[str, Any]:
    path = path.expanduser()
    result: dict[str, Any] = {"config": str(path), "exists": path.exists()}
    if not path.exists():
        result["next"] = ["jarvis setup init"]
        return result
    try:
        cfg = load(path)
    except ConfigError as exc:
        result["problems"] = exc.problems
        result["next"] = [
            f"fix the problems in {path} with 'jarvis setup set' or 'jarvis setup remove'"
        ]
        return result
    jarvis = Jarvis(cfg)
    env_path = _env_path(path)
    instances = []
    next_steps: list[str] = []
    for row in jarvis.providers(check=check):
        spec = next(p for p in cfg.providers if p.full_name == row["name"])
        entry = dict(row)
        try:
            cls = registry.get(spec.type)
        except KeyError:
            instances.append(entry)
            continue
        merged = {**spec.account, **spec.options}
        missing = [
            {"field": f.name, "ref": merged[f.name]}
            for f in contract.secret_fields(cls)
            if isinstance(merged.get(f.name), str)
            and not secret_entry.is_set(merged[f.name], env_path)
        ]
        if missing:
            entry["missing_secrets"] = missing
            if spec.enabled:
                next_steps.append(f"jarvis setup secret {spec.full_name}")
        instances.append(entry)
        if row.get("status") == "broken":
            next_steps.append(f"fix {spec.full_name}: {row.get('error')}")
    result.update(
        mode=cfg.mode,
        timezone=cfg.timezone,
        instances=instances,
        deliveries={name: {"to": d.to, "file": d.file} for name, d in cfg.deliver.items()},
    )
    present = {p.category for p in cfg.providers if p.enabled}
    if not present & set(INPUT_CATEGORIES):
        next_steps.append(
            "jarvis setup add mail.<name> --type imap --preset gmail|icloud|fastmail|other"
        )
    if "store" not in present:
        next_steps.append("jarvis setup add store.local --type folder --preset local")
    if not cfg.deliver:
        next_steps.append("jarvis setup deliver morning --to mail.<name>:me --file store.local")
    result["workflows"] = {}
    for name, w in cfg.workflows.items():
        entry = {
            "sources": w.sources or ["all"],
            "since": w.since,
            "until": w.until,
            "deliver": w.deliver,
        }
        if w.schedule:
            entry.update(
                schedule=w.schedule.describe(),
                agent=w.agent,
                only_if_new=w.only_if_new,
                installed=jobs.installed(name),
            )
            if not entry["installed"]:
                next_steps.append(f"jarvis setup schedule {name}   (reinstall its job)")
        last = runs.recent(cfg.state_dir, name, limit=3)
        if last:
            entry["recent_runs"] = last
        result["workflows"][name] = entry
    if "morning" not in cfg.workflows:
        next_steps.append(
            "set up the morning brief: ask the user (see the morning skill), then "
            "jarvis setup workflow morning --sources ... --deliver-to ..."
        )
    if not check:
        next_steps.append("jarvis setup check")
    result["next"] = next_steps
    return result


# ----- writing -----------------------------------------------------------------


def init(path: Path, timezone: str | None = None) -> dict[str, Any]:
    path = path.expanduser()
    if path.exists():
        return {"created": False, "config": str(path), **_next(path)}
    cf = ConfigFile(path)
    cf.set_setting("mode", "suggest")
    tz = timezone or detect_timezone()
    if tz:
        cf.set_setting("timezone", tz)
    cf.add_provider("store.local", "folder", {"path": "~/.local/share/jarvis/store"})
    cf.save()
    return {"created": True, "config": str(path), "timezone": tz, **_next(path)}


def _coerce_sets(cls, sets: dict[str, str]) -> dict[str, Any]:
    fields = {f.name: f for f in cls.fields}
    out: dict[str, Any] = {}
    for key, raw in sets.items():
        top, _, sub = key.partition(".")
        f = fields.get(top)
        if f is None:
            raise SetupError(
                f"type {cls.type_name!r} has no option {top!r} (known: {', '.join(fields)})"
            )
        if f.kind == "secret":
            raise SetupError(
                f"{top} is a secret: set it with 'jarvis setup secret', never on the command line"
            )
        try:
            if sub:  # destinations.me=you@x -> {"destinations": {"me": "you@x"}}
                if f.kind != "map":
                    raise SetupError(f"{top} is not a map; can't set {key}")
                out.setdefault(top, {})[sub] = raw
            else:
                out[top] = None if raw == "" else contract.coerce(f, raw)
        except ValueError as exc:
            raise SetupError(str(exc)) from None
    return out


def _secret_ref(instance: str, field: str) -> str:
    if secret_entry.keyring_usable():
        return f"keychain:jarvis/{instance}" + ("" if field == "password" else f".{field}")
    return secret_entry.env_ref(instance, field)


def add(
    path: Path, instance: str, ptype: str, preset: str | None, sets: dict[str, str]
) -> dict[str, Any]:
    path = path.expanduser()
    if not path.exists():
        init(path)
    try:
        cls = registry.get(ptype)
        category, _ = ConfigFile.split(instance)
    except (KeyError, ValueError) as exc:
        raise SetupError(str(exc).strip('"')) from None
    if category not in cls.categories:
        raise SetupError(f"type {ptype!r} serves {sorted(cls.categories)}, not {category}")
    options: dict[str, Any] = {}
    chosen = None
    if preset:
        try:
            chosen = contract.preset(cls, preset)
        except ValueError as exc:
            raise SetupError(str(exc)) from None
        options.update(chosen.values)
    for key, value in _coerce_sets(cls, sets).items():
        if isinstance(value, dict) and isinstance(options.get(key), dict):
            options[key] = {**options[key], **value}
        elif value is not None:
            options[key] = value
    for f in contract.secret_fields(cls):
        options.setdefault(f.name, _secret_ref(instance, f.name))
    cf = ConfigFile(path)
    try:
        cf.add_provider(instance, ptype, options)
        cf.save()
    except (ValueError, ConfigError) as exc:
        raise SetupError(str(exc)) from None
    missing = [
        {"field": f.name, "help": f.help, "example": f.example}
        for f in cls.fields
        if f.required and f.kind != "secret" and options.get(f.name) in (None, "", [], {})
    ]
    result: dict[str, Any] = {"added": instance, "type": ptype, "preset": preset}
    if missing:
        result["missing"] = missing
    nxt = [f"jarvis setup set {instance} {m['field']}=<value>" for m in missing]
    if contract.secret_fields(cls):
        result["secret_help"] = chosen.secret_help if chosen else ""
        nxt.append(f"jarvis setup secret {instance}")
    if contract.describe(cls)["can_discover"]:
        nxt.append(f"jarvis setup discover {instance} --apply")
    nxt.append(f"jarvis setup check {instance}")
    result["next"] = nxt
    return result


def set_options(path: Path, instance: str, sets: dict[str, str]) -> dict[str, Any]:
    cf = ConfigFile(path)
    table = cf.provider(instance)
    if table is None:
        raise SetupError(f"no instance {instance}")
    cls = registry.get(str(table["type"]))
    values = _coerce_sets(cls, sets)
    for key, value in values.items():
        if isinstance(value, dict) and isinstance(table.get(key), dict):
            values[key] = {**table[key].unwrap(), **value}
    try:
        cf.set_options(instance, values)
        cf.save()
    except (ValueError, ConfigError) as exc:
        raise SetupError(str(exc)) from None
    return {"updated": instance, "set": sorted(values), "next": [f"jarvis setup check {instance}"]}


def enable(path: Path, instance: str, on: bool) -> dict[str, Any]:
    cf = ConfigFile(path)
    try:
        cf.set_options(instance, {"enabled": None if on else False})
        cf.save()
    except (ValueError, ConfigError) as exc:
        raise SetupError(str(exc)) from None
    return {"instance": instance, "enabled": on}


def remove(path: Path, instance: str) -> dict[str, Any]:
    cf = ConfigFile(path)
    try:
        cf.remove_provider(instance)
        backup = cf.save()
    except (ValueError, ConfigError) as exc:
        raise SetupError(str(exc)) from None
    return {
        "removed": instance,
        "backup": str(backup) if backup else None,
        "note": "secrets stay in the keyring; nothing else was deleted",
    }


def deliver(path: Path, name: str, to: list[str], file: list[str]) -> dict[str, Any]:
    cf = ConfigFile(path)
    cf.set_delivery(name, to, file)
    try:
        cf.save()
    except ConfigError as exc:
        raise SetupError(str(exc)) from None
    return {"delivery": name, "to": to, "file": file}


def workflow(
    path: Path,
    name: str,
    sources: list[str] | None,
    since: str | None,
    until: str | None,
    deliver_to: list[str] | None,
    file: list[str] | None,
) -> dict[str, Any]:
    """Create or update [workflow.<name>] and, with --deliver-to, its [deliver.<name>]."""
    path = path.expanduser()
    cf = ConfigFile(path)
    values: dict[str, Any] = {}
    if sources is not None:
        values["sources"] = sources
    if since:
        values["since"] = since
    if until:
        values["until"] = until
    if deliver_to is not None or file is not None:
        current = load(path).deliver.get(name) if path.exists() else None
        to = deliver_to if deliver_to is not None else (current.to if current else [])
        stores = file if file is not None else (current.file if current else [])
        if not stores:
            stores = [p.full_name for p in load(path).providers if p.category == "store"][:1]
        cf.set_delivery(name, to, stores)
        values["deliver"] = name
    cf.set_workflow(name, values)
    try:
        cf.save()
    except ConfigError as exc:
        raise SetupError(str(exc)) from None
    spec = load(path).workflows[name]
    return {
        "workflow": name,
        "sources": spec.sources or ["all"],
        "since": spec.since,
        "until": spec.until,
        "deliver": spec.deliver,
        "next": [
            f"save the user's preferences with the store_put tool, key {name}/preferences",
            f"try it: run the {name} workflow (gather with workflow={name!r})",
        ],
    }


def schedule(
    path: Path,
    name: str,
    *,
    every: str | None = None,
    at: str | None = None,
    between: str | None = None,
    days: str | None = None,
    agent: str | None = None,
    model: str | None = None,
    only_if_new: bool | None = None,
    off: bool = False,
    install: bool = True,
    kind: str | None = None,
    home: Path | None = None,
    run: jobs.Runner | None = None,
) -> dict[str, Any]:
    """Run a workflow on a schedule: save it in [workflow.<name>] and install the OS job."""
    path = path.expanduser()
    cfg = load(path)
    spec = cfg.workflows.get(name)
    if spec is None:
        raise SetupError(
            f"no [workflow.{name}] yet: set the workflow up first (jarvis setup workflow {name} ...)"
        )
    job_args: dict[str, Any] = {"kind": kind, "home": home}
    if run is not None:
        job_args["run"] = run
    cf = ConfigFile(path)
    if off:
        cf.set_workflow(name, {"schedule": None})
        try:
            cf.save()
        except ConfigError as exc:
            raise SetupError(str(exc)) from None
        removed = jobs.uninstall(name, **job_args) if install else {}
        return {"workflow": name, "schedule": None, **removed}

    values: dict[str, Any] = {}
    if every or at or between or days:
        if not (every or at) and spec.schedule:  # e.g. only --days: keep the times
            raw = dict(spec.schedule.raw)
            every, at = raw.get("every"), ",".join(raw.get("at", [])) or None
            between = between or raw.get("between")
        try:
            values["schedule"] = schedule_mod.normalize(every, at, between, days)
        except schedule_mod.ScheduleError as exc:
            raise SetupError(str(exc)) from None
    elif spec.schedule is None:
        raise SetupError("give --every (e.g. 15m) or --at (e.g. 10:00,14:00,18:00)")
    if agent:
        if agent not in agents.AGENTS:
            raise SetupError(f"agent must be one of {list(agents.AGENTS)}")
        values["agent"] = agent
    elif not spec.agent:
        found = [a.name for a in agents.detect()]
        if len(found) != 1:
            raise SetupError(
                "which agent should run it? Ask the user, then pass --agent "
                + "|".join(found or list(agents.AGENTS))
            )
        values["agent"] = found[0]
    if model is not None:
        values["model"] = model or None
    if only_if_new is not None:
        values["only_if_new"] = only_if_new
    cf.set_workflow(name, values)
    try:
        cf.save()
    except ConfigError as exc:
        raise SetupError(str(exc)) from None

    cfg = load(path)
    spec = cfg.workflows[name]
    assert spec.schedule is not None
    result: dict[str, Any] = {
        "workflow": name,
        "schedule": spec.schedule.describe(),
        "agent": spec.agent,
        "model": spec.model,
        "only_if_new": spec.only_if_new,
    }
    if install:
        command = [agents.jarvis_executable(), "--config", str(path.absolute()), "run", name]
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(home or Path.home())}
        log = cfg.state_dir / "logs" / f"{name}.log"
        try:
            result.update(
                jobs.install(name, spec.schedule, command, env, log, tz=cfg.timezone, **job_args)
            )
        except jobs.JobError as exc:
            raise SetupError(str(exc)) from None
        result["log"] = str(log)
    result["next"] = [
        f"jarvis run {name} --dry-run   (shows what a scheduled run would do)",
        f"jarvis run {name}             (one real run now)",
    ]
    return result


def set_mode(path: Path, mode: str) -> dict[str, Any]:
    cf = ConfigFile(path)
    cf.set_setting("mode", mode)
    try:
        cf.save()
    except ConfigError as exc:
        raise SetupError(str(exc)) from None
    return {"mode": mode}


# ----- secrets, discovery, checks ----------------------------------------------


def secret(
    path: Path, instance: str, field: str | None, wait: bool, timeout: float
) -> dict[str, Any]:
    path = path.expanduser()
    cf = ConfigFile(path)
    table = cf.provider(instance)
    if table is None:
        raise SetupError(f"no instance {instance}")
    cls = registry.get(str(table["type"]))
    secret_fields = contract.secret_fields(cls)
    if not secret_fields:
        raise SetupError(f"type {cls.type_name!r} has no secrets")
    f = next((s for s in secret_fields if s.name == field), None) if field else secret_fields[0]
    if f is None:
        raise SetupError(f"{instance} has no secret field {field!r}")
    ref = table.get(f.name)
    if not isinstance(ref, str) or not ref:
        ref = _secret_ref(instance, f.name)
        cf.set_options(instance, {f.name: ref})
        cf.save()
    ref = str(ref)
    env_path = _env_path(path)
    if wait:
        ok = secret_entry.wait_for(ref, env_path, timeout)
        return {
            "instance": instance,
            "field": f.name,
            "set": ok,
            "next": [f"jarvis setup check {instance}"]
            if ok
            else ["ask the user to finish the form"],
        }
    help_text = _secret_help(cls, table) or f.help
    title = f"{instance}: {f.name}"
    if sys.stdin.isatty() and sys.stdout.isatty():
        print(f"{title}\n{help_text}", file=sys.stderr)
        value = getpass.getpass("value (hidden): ")
        secret_entry.save(ref, value, env_path)
        return {
            "instance": instance,
            "field": f.name,
            "set": True,
            "next": [f"jarvis setup check {instance}"],
        }
    form = secret_entry.start_form(ref, title, help_text, env_path)
    return {
        "instance": instance,
        "field": f.name,
        "set": False,
        "form": form,
        "tell_user": (
            f"Open {form['url']} and paste the {f.name} for {instance}. {help_text} "
            "It goes straight to this machine's keyring; I never see it."
        ),
        "next": [f"jarvis setup secret {instance} --wait"],
    }


def _secret_help(cls, table) -> str:
    """Help from the preset this instance came from (matched on host), e.g. Gmail's app password page."""
    for p in cls.presets:
        match = {k: v for k, v in p.values.items() if k in ("host", "server")}
        if not match and len(cls.presets) == 1:
            return p.secret_help
        if match and all(table.get(k) == v for k, v in match.items()):
            return p.secret_help
    return ""


def discover(path: Path, instance: str, apply: bool) -> dict[str, Any]:
    jarvis = Jarvis(load(path))
    try:
        provider = jarvis.provider(instance)
        found = provider.discover()
    except Exception as exc:
        raise SetupError(str(exc)) from None
    result: dict[str, Any] = {"instance": instance, **found}
    if apply and found.get("suggest"):
        cf = ConfigFile(path)
        cf.set_options(instance, found["suggest"])
        cf.save()
        result["applied"] = True
    return result


def check(path: Path, instance: str | None) -> dict[str, Any]:
    jarvis = Jarvis(load(path))
    rows = jarvis.providers(check=True)
    if instance:
        rows = [r for r in rows if r["name"] == instance]
        if not rows:
            raise SetupError(f"no instance {instance}")
    bad = [r for r in rows if r["status"] in ("broken", "unreachable")]
    return {
        "ok": not bad,
        "providers": rows,
        "next": ["jarvis setup status" if bad else "jarvis setup mcp"],
    }


def first_run(path: Path, yes: bool = False, ask=None) -> dict[str, Any]:
    """`jarvis setup` with no arguments: create the config, connect detected agents."""
    from . import agents

    created = init(path)
    found = agents.detect()
    connected = []
    skipped = []
    for agent in found:
        if yes or (ask is not None and ask(f"Connect Jarvis to {agent.label}?")):
            connected.append(agents.connect(agent.name))
        else:
            skipped.append(agent.name)
    return {
        "config": created["config"],
        "created": created["created"],
        "agents_found": [a.name for a in found],
        "connected": connected,
        "skipped": skipped,
    }


def mcp(client: str | None) -> dict[str, Any]:
    """How to register the server with an agent by hand (`jarvis connect` does it for you)."""
    from . import agents

    command = agents.serve_command()
    configs: dict[str, Any] = {
        a.name: {"run": [*a.add, "--", *command], "skills_dir": a.skills_dir}
        for a in agents.AGENTS.values()
    }
    configs["generic"] = {
        "mcpServers": {"jarvis": {"command": command[0], "args": command[1:]}},
        "transport": "stdio",
    }
    if client:
        if client not in configs:
            raise SetupError(f"unknown client {client!r} (known: {', '.join(configs)})")
        return {"client": client, **configs[client]}
    return configs


def _next(path: Path) -> dict[str, Any]:
    return {"next": status(path)["next"]}
