"""`jarvis setup`: configure Jarvis by contract, driven by an agent or a person.

Every function returns JSON-friendly data with a `next` list of suggested
commands, so an agent can follow the loop: status -> add -> login or secret ->
discover -> check.
"""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path
from typing import Any

from . import contract, registry, secret_entry
from .categories import CATEGORIES
from .config import RETIRED_SETTINGS, ConfigError, load
from .configfile import ConfigFile
from .core import Jarvis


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
    return {"categories": {c.name: c.summary for c in CATEGORIES.values()}, "types": out}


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
    result.update(timezone=cfg.timezone, instances=instances)
    from . import settings as settings_mod  # settings uses setup: imported here

    found = settings_mod.current(path)
    result["settings"] = {"kb": found["kb"], "documents": found["documents"]}
    if found["to_ask"]:
        next_steps.append(
            "ask the user what's in settings.to_ask (the configure skill), then save it "
            "with the configure tool or: jarvis call configure key=value ..."
        )
        result["to_ask"] = found["to_ask"]
    if cfg.retired:
        result["retired"] = cfg.retired
        next_steps += [f"jarvis setup remove {name}" for name in cfg.retired]
    if not cfg.providers:
        next_steps.append(
            "jarvis setup add publish.<name> --type writeas --preset write.as --set collection=<blog>"
        )
    elif not check:
        next_steps.append("jarvis setup check")
    result["next"] = next_steps
    return result


# ----- writing -----------------------------------------------------------------


def init(path: Path, timezone: str | None = None) -> dict[str, Any]:
    path = path.expanduser()
    if path.exists():
        return {"created": False, "config": str(path), **_next(path)}
    cf = ConfigFile(path)
    tz = timezone or detect_timezone()
    if tz:
        cf.set_setting("timezone", tz)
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
    if cls.login_field():
        result["tell_user"] = (
            f"In a terminal, run: jarvis setup login {instance}. It asks for your user name "
            "and password, keeps only the access token it gets, and I never see either."
        )
        nxt.append(f"the user runs: jarvis setup login {instance}")
    elif contract.secret_fields(cls):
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
    """Remove an instance, or a retired section or setting of the older server."""
    cf = ConfigFile(path)
    try:
        if instance in RETIRED_SETTINGS:
            cf.remove_setting(instance)
        else:
            cf.remove_provider(instance)
        backup = cf.save()
    except (ValueError, ConfigError) as exc:
        raise SetupError(str(exc)) from None
    return {
        "removed": instance,
        "backup": str(backup) if backup else None,
        "note": "secrets stay in the keyring; nothing else was deleted",
    }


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


def login(path: Path, instance: str, user: str, password: str) -> dict[str, Any]:
    """Trade a user name and password, typed by the user, for a token; keep only the token."""
    path = path.expanduser()
    cf = ConfigFile(path)
    table = cf.provider(instance)
    if table is None:
        raise SetupError(f"no instance {instance}")
    cls = registry.get(str(table["type"]))
    field = cls.login_field()
    if field is None:
        raise SetupError(
            f"type {cls.type_name!r} has no login; use: jarvis setup secret {instance}"
        )
    ref = table.get(field)
    if not isinstance(ref, str) or not ref:
        ref = _secret_ref(instance, field)
        cf.set_options(instance, {field: ref})
        cf.save()
    try:
        provider = Jarvis(load(path)).provider(instance)
        token = provider.login(user, password)
    except Exception as exc:
        raise SetupError(str(exc)) from None
    secret_entry.save(str(ref), token, _env_path(path))
    return {
        "instance": instance,
        "field": field,
        "set": True,
        "next": [f"jarvis setup check {instance}"],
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
        "next": ["jarvis setup status"] if bad else [],
    }


def _next(path: Path) -> dict[str, Any]:
    return {"next": status(path)["next"]}
